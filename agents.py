"""Three agents that share one Meko datapack instead of passing context around.

Finder  reads listings from public APIs and writes what it learned to shared memory.
Judge   answers the four questions we actually ask before entering, and records why.
Verifier checks the record later and marks what it can confirm.

Each agent gets its own agent_id in Meko, so memories are written into separate
collections but retrieved across all of them by context_search. That is the point:
the Judge reads what the Finder stored without the Finder's transcript.
"""
from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from meko_client import MekoMCP


@dataclass
class Agent:
    name: str
    meko: MekoMCP
    conversation_id: str = field(init=False, default="")
    _index: dict[str, dict[str, Any]] | None = field(init=False, default=None, repr=False)
    _datapack_id: str = field(init=False, default="", repr=False)

    def __post_init__(self) -> None:
        conv = self.meko.call("conversation_create", {"agent_id": self.name, "title": f"{self.name} run"})
        self.conversation_id = conv["id"]

    def remember(self, text: str, metadata: dict[str, Any] | None = None) -> str:
        res = self.meko.call(
            "memory_add",
            {
                "text": text,
                "conversation_id": self.conversation_id,
                "agent_id": self.name,
                "metadata": json.dumps(metadata) if metadata else None,
            },
        )
        return res["results"][0]["id"]

    def listing_index(self) -> dict[str, dict[str, Any]]:
        """Exact index of every listing record in the datapack, keyed by slug.

        Retrieval is ranked, so it can miss a record that is definitely there.
        Writes and corrections must not depend on that, so they use this instead:
        one paged read of the datapack, matched on the record's own slug tail.
        """
        if self._index is not None:
            return self._index
        index: dict[str, dict[str, Any]] = {}
        page = 1
        while True:
            res = self.meko.call("memory_get_all", {
                "conversation_id": self.conversation_id,
                "page_size": 100,
                "page": page,
            }) or {}
            for row in res.get("memories", []) or []:
                text = (row.get("data") or "").strip()
                if not text.startswith("Listing:"):
                    continue
                marker = text.rfind("slug ")
                if marker == -1:
                    continue
                slug = text[marker + 5:].strip()
                index.setdefault(slug, {"id": row.get("id"), "text": text})
            if page >= (res.get("total_pages") or 1):
                break
            page += 1
        self._index = index
        return index

    def recall(self, query: str, limit: int = 5, force_source: str | None = None) -> list[dict[str, Any]]:
        args: dict[str, Any] = {
            "query": query,
            "conversation_id": self.conversation_id,
            "agent_id": self.name,
            "limit": limit,
        }
        if force_source:
            args["force_source"] = force_source
        res = self.meko.call("context_search", args)
        out: list[dict[str, Any]] = []
        results = res.get("results", {}) or {}
        for source in ("memory", "knowledge_base", "conversation"):
            for hit in results.get(source) or []:
                out.append({"source": source, **hit} if isinstance(hit, dict) else {"source": source, "text": str(hit)})
        return out


SUPERTEAM_API = "https://earn.superteam.fun/api/listings/?isWinnersAnnounced=false&take=50&type=bounty"
DEVPOST_API = "https://devpost.com/api/hackathons?status%5B%5D=open&limit=40&page={page}"


class _Redirect308(urllib.request.HTTPRedirectHandler):
    """urllib does not follow 308, and the Earn API answers with one."""

    def http_error_308(self, req, fp, code, msg, headers):  # noqa: D401
        return self.http_error_302(req, fp, code, msg, headers)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, 307 if code == 308 else code, msg, headers, newurl)


def _get_json(url: str) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "contextcon-agents/0.1"})
    opener = urllib.request.build_opener(_Redirect308)
    with opener.open(req, timeout=30) as resp:
        return json.loads(resp.read())


def _strip_html(value: str) -> str:
    import re

    return re.sub(r"<[^>]+>", "", value or "").strip()


class Finder(Agent):
    """Two real sources, normalised into one record shape.

    The field names stay honest: Devpost publishes registrations, Superteam
    publishes submissions, and the record says which it is.
    """

    def fetch(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for item in _get_json(SUPERTEAM_API):
            out.append({
                "source": "superteam",
                "slug": item["slug"],
                "title": item["title"],
                "sponsor": item["sponsor"]["name"],
                "reward": f"{item['rewardAmount']} {item['token']}",
                "deadline": item["deadline"][:10],
                "field_label": "submissions",
                "field_count": item["_count"]["Submission"],
            })
        for page in (1, 2, 3):
            for h in _get_json(DEVPOST_API.format(page=page)).get("hackathons", []):
                out.append({
                    "source": "devpost",
                    "slug": h["url"].rstrip("/").split("//")[-1].split(".")[0],
                    "title": h["title"],
                    "sponsor": h.get("organization_name") or "Devpost",
                    "reward": _strip_html(h.get("prize_amount", "")),
                    "deadline": h.get("time_left_to_submission", ""),
                    "field_label": "registrations",
                    "field_count": h.get("registrations_count", 0),
                })
        return out

    @staticmethod
    def listing_text(item: dict[str, Any]) -> str:
        return (
            f"Listing: {item['title']} | source {item['source']} | sponsor {item['sponsor']} | "
            f"reward {item['reward']} | deadline {item['deadline']} | "
            f"{item['field_label']} {item['field_count']} | slug {item['slug']}"
        )

    def record(self, listings: list[dict[str, Any]]) -> list[str]:
        """Write one memory per listing, skipping any already stored.

        The check is exact: a memory counts as this listing only when its own
        metadata slug matches. Matching on text is how `hackstead` once went
        missing, because a slug is a substring of many other records.
        """
        ids = []
        index = self.listing_index()
        for item in listings:
            if item["slug"] in index:
                ids.append("existing")
                continue
            ids.append(self.remember(self.listing_text(item), {"slug": item["slug"], "source": item["source"]}))
        self._index = None
        return ids


class Judge(Agent):
    FOUR_QUESTIONS = (
        "what the prize actually pays",
        "when it closes",
        "whether one person can enter alone",
        "what signing up demands: email only, or an ID, a phone, a card",
    )

    def datapack_id(self) -> str:
        if self._datapack_id:
            return self._datapack_id
        res = self.meko.call("datapack_list", {"conversation_id": self.conversation_id}) or []
        rows = res if isinstance(res, list) else (res.get("datapacks") or res.get("results") or [])
        self._datapack_id = (rows[0].get("id") if rows else "") or ""
        return self._datapack_id

    def rules(self, query: str, limit: int = 2) -> list[str]:
        """Ask the datapack's knowledge base what our own screening rules say.

        The knowledge base holds rules.md: the four questions and the lessons
        that came from losing. It is knowledge, not memory, so it is written
        once and read by every agent.
        """
        res = self.meko.call("knowledgebase_search", {
            "query": query,
            "conversation_id": self.conversation_id,
            "agent_id": self.name,
            "limit": limit,
            "datapack_id": self.datapack_id(),
        }) or {}
        return [r.get("chunk_text", "")[:400] for r in (res.get("results") or [])]

    def assess(self, slug: str) -> dict[str, Any]:
        hits = self.recall(f"{slug} prize deadline eligibility submissions", limit=6)
        # match the listing record, not one of this agent's own decision records
        def _is_listing(h: dict[str, Any]) -> bool:
            text = h.get("memory") or h.get("text") or ""
            return text.startswith("Listing:") and slug in text

        listing = next((h for h in hits if _is_listing(h)), None)
        if listing is None:
            # retrieval is ranked and can miss a record that exists: ask the index
            row = self.listing_index().get(slug)
            if row is not None:
                listing = {"memory": row["text"], "id": row["id"]}
        verdict: dict[str, Any] = {"slug": slug, "found": bool(listing), "hits": len(hits)}
        if listing:
            text = listing.get("memory") or listing.get("text") or ""
            for key, marker in (("reward", "reward "), ("deadline", "deadline "),
                                ("field", "submissions "), ("field", "registrations ")):
                if marker in text:
                    verdict[key] = text.split(marker)[1].split(" |")[0]
        rule = self.rules(f"{slug} eligibility and prize rules", limit=1)
        verdict["rule"] = rule[0].split("\n")[-1][:160] if rule else "no rule matched"
        self.remember(
            "Judge decision for " + slug + ": " + json.dumps(verdict)
            + " | questions asked: " + "; ".join(self.FOUR_QUESTIONS),
            {"slug": slug, "kind": "decision"},
        )
        return verdict


class Verifier(Agent):
    def check(self, slug: str) -> dict[str, Any]:
        prior = self.recall(f"{slug} decision and eligibility", limit=6)
        return {"slug": slug, "saw": len(prior), "sources": sorted({p["source"] for p in prior})}

    def refresh(self, item: dict[str, Any]) -> dict[str, Any]:
        """Re-read the source and correct the stored record if it drifted.

        Shared memory is a cache. A memory keeps the count it was written with,
        so the verifier compares it with the live value and rewrites the record
        when they disagree. The cache is allowed to be old, but not to stay old.
        """
        slug = item["slug"]
        row = self.listing_index().get(slug)
        stored = {"id": row["id"], "memory": row["text"]} if row else None
        if stored is None:
            return {"slug": slug, "refreshed": False, "reason": "no record"}
        old_text = stored.get("memory") or ""
        marker = f"{item['field_label']} "
        try:
            old_count = old_text.split(marker)[1].split(" |")[0]
        except IndexError:
            return {"slug": slug, "refreshed": False, "reason": "unparsable record"}
        new_count = str(item["field_count"])
        if old_count == new_count:
            return {"slug": slug, "refreshed": False, "old": old_count, "new": new_count}
        self.meko.call("memory_update", {
            "memory_id": stored["id"],
            "text": Finder.listing_text(item),
            "conversation_id": self.conversation_id,
            "agent_id": self.name,
        })
        self._index = None
        self.remember(
            f"Verifier correction for {slug}: stored {item['field_label']} was {old_count}, "
            f"live source says {new_count}. Record updated.",
            {"slug": slug, "kind": "correction"},
        )
        return {"slug": slug, "refreshed": True, "old": old_count, "new": new_count}
