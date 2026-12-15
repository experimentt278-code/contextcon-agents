"""Measure what the two architectures cost in prompt tokens, at several sizes.

Baseline: the usual way. A shared transcript grows as each agent adds what it
learned, and every agent is handed the whole transcript.

Meko: each agent retrieves only the memories that match its query.

Same listings, same work, same order. Token counts come from tiktoken's
cl100k_base as a documented proxy for any BPE tokenizer.
"""
from __future__ import annotations

import json

import tiktoken

from agents import Finder, Judge, Verifier
from meko_client import MekoMCP

ENC = tiktoken.get_encoding("cl100k_base")
SIZES = (10, 20, 33)


def toks(text: str) -> int:
    return len(ENC.encode(text))


def main() -> None:
    meko = MekoMCP()
    meko.initialize()
    finder, judge, verifier = Finder("finder", meko), Judge("judge", meko), Verifier("verifier", meko)

    listings = finder.fetch()
    print(f"{len(listings)} listings from superteam + devpost")
    # memories are already in the datapack; record() is idempotent but slow, so skip it here

    meko_per_listing: list[int] = []
    for item in listings:
        hits = judge.recall(f"{item['slug']} prize deadline eligibility", limit=3)
        payload = "\n".join((h.get("memory") or h.get("text") or "") for h in hits)
        vhits = verifier.recall(f"{item['slug']} decision and eligibility", limit=3)
        vpayload = "\n".join((h.get("memory") or h.get("text") or "") for h in vhits)
        meko_per_listing.append(toks(payload) + toks(vpayload) + toks(finder.listing_text(item)))

    base_per_listing: list[int] = []
    history = ""
    for item in listings:
        text = finder.listing_text(item)
        step = toks(history + text)
        history += text + "\n"
        step += toks(history)
        history += f"Judge decision for {item['slug']}\n"
        step += toks(history)
        history += f"Verifier: confirmed {item['slug']}\n"
        base_per_listing.append(step)

    rows = []
    for n in SIZES:
        n = min(n, len(listings))
        base = sum(base_per_listing[:n])
        mk = sum(meko_per_listing[:n])
        rows.append({
            "listings": n,
            "baseline_tokens": base,
            "meko_tokens": mk,
            "reduction_pct": round(100 * (1 - mk / base), 1),
            "baseline_mean_step": round(base / (3 * n), 1),
            "meko_mean_step": round(mk / (3 * n), 1),
        })
    print(json.dumps(rows, indent=2))

    for row in rows:
        meko.call("track_token_usage", {
            "conversation_id": finder.conversation_id,
            "name": f"token measurement: {row['listings']} listings, baseline vs meko",
            "input_tokens": row["baseline_tokens"] + row["meko_tokens"],
            "output_tokens": 0,
            "model": "cl100k_base-proxy",
        })
    print("traces recorded")


if __name__ == "__main__":
    main()
