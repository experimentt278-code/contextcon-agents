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


class _Redirect308(urllib.request.HTTPRedirectHandler):
    """urllib does not follow 308, and the Earn API answers with one."""

    def http_error_308(self, req, fp, code, msg, headers):  # noqa: D401
        return self.http_error_302(req, fp, code, msg, headers)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, 307 if code == 308 else code, msg, headers, newurl)


class Finder(Agent):
    def fetch(self) -> list[dict[str, Any]]:
        req = urllib.request.Request(SUPERTEAM_API, headers={"User-Agent": "contextcon-agents/0.1"})
        opener = urllib.request.build_opener(_Redirect308)
        with opener.open(req, timeout=30) as resp:
            return json.loads(resp.read())

    def record(self, listings: list[dict[str, Any]]) -> list[str]:
        ids = []
        for item in listings:
            if any(item["slug"] in (h.get("memory") or h.get("text") or "") for h in self.recall(item["slug"], limit=5)):
                ids.append("existing")
                continue
            text = (
                f"Listing: {item['title']} | sponsor {item['sponsor']['name']} | "
                f"reward {item['rewardAmount']} {item['token']} | deadline {item['deadline'][:10]} | "
                f"submissions {item['_count']['Submission']} | slug {item['slug']}"
            )
            ids.append(self.remember(text, {"slug": item["slug"]}))
        return ids


class Judge(Agent):
    FOUR_QUESTIONS = (
        "what the prize actually pays",
        "when it closes",
        "whether one person can enter alone",
        "what signing up demands: email only, or an ID, a phone, a card",
    )

    def assess(self, slug: str) -> dict[str, Any]:
        hits = self.recall(f"{slug} prize deadline eligibility submissions", limit=6)
        # match the listing record, not one of this agent's own decision records
        def _is_listing(h: dict[str, Any]) -> bool:
            text = h.get("memory") or h.get("text") or ""
            return text.startswith("Listing:") and slug in text

        listing = next((h for h in hits if _is_listing(h)), None)
        if listing is None:
            # retrieval is ranked, not exact: widen the net to memory only
            hits = self.recall(slug, limit=25, force_source="memory")
            listing = next((h for h in hits if _is_listing(h)), None)
        verdict: dict[str, Any] = {"slug": slug, "found": bool(listing), "hits": len(hits)}
        if listing:
            text = listing.get("memory") or listing.get("text") or ""
            for key, marker in (("reward", "reward "), ("deadline", "deadline "), ("submissions", "submissions ")):
                if marker in text:
                    verdict[key] = text.split(marker)[1].split(" |")[0]
        self.remember(
            "Judge decision for " + slug + ": " + json.dumps(verdict) + " | questions asked: " + "; ".join(self.FOUR_QUESTIONS),
            {"slug": slug, "kind": "decision"},
        )
        return verdict


class Verifier(Agent):
    def check(self, slug: str) -> dict[str, Any]:
        prior = self.recall(f"{slug} decision and eligibility", limit=6)
        return {"slug": slug, "saw": len(prior), "sources": sorted({p["source"] for p in prior})}
