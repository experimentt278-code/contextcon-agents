"""Measure what the two architectures actually cost in prompt tokens.

Baseline: the usual way. A shared transcript grows as each agent adds what it
learned, and every agent is handed the whole transcript.

Meko: each agent retrieves only the memories that match its query, and nothing
else is sent.

Both modes run over the same listings. Token counts come from tiktoken's
cl100k_base as a documented proxy for any BPE tokenizer.
"""
from __future__ import annotations

import json

import tiktoken

from agents import Finder, Judge, Verifier
from meko_client import MekoMCP

ENC = tiktoken.get_encoding("cl100k_base")
N = 10


def toks(text: str) -> int:
    return len(ENC.encode(text))


def listing_text(item: dict) -> str:
    return (
        f"Listing: {item['title']} | sponsor {item['sponsor']['name']} | "
        f"reward {item['rewardAmount']} {item['token']} | deadline {item['deadline'][:10]} | "
        f"submissions {item['_count']['Submission']} | slug {item['slug']}"
    )


def main() -> None:
    meko = MekoMCP()
    meko.initialize()
    finder = Finder("finder", meko)
    judge = Judge("judge", meko)
    verifier = Verifier("verifier", meko)

    listings = finder.fetch()[:N]
    print(f"{len(listings)} listings")

    history = ""
    base_steps = []
    for item in listings:
        text = listing_text(item)
        base_steps.append(toks(history + text))
        history += text + "\n"
        decision = (
            f"Judge decision for {item['slug']}: reward {item['rewardAmount']} {item['token']}, "
            f"deadline {item['deadline'][:10]}, submissions {item['_count']['Submission']}"
        )
        base_steps.append(toks(history))
        history += decision + "\n"
        base_steps.append(toks(history))
        history += f"Verifier: confirmed {item['slug']}\n"
    base_total = sum(base_steps)

    finder.record(listings)
    meko_steps = []
    for item in listings:
        hits = judge.recall(f"{item['slug']} prize deadline eligibility submissions", limit=3)
        meko_steps.append(toks("\n".join((h.get("memory") or h.get("text") or "") for h in hits)))
        vhits = verifier.recall(f"{item['slug']} decision and eligibility", limit=3)
        meko_steps.append(toks("\n".join((h.get("memory") or h.get("text") or "") for h in vhits)))
        meko_steps.append(toks(listing_text(item)))
    meko_total = sum(meko_steps)

    print(json.dumps({
        "mode": "baseline transcript",
        "steps": len(base_steps),
        "total_tokens": base_total,
        "mean_per_step": round(base_total / len(base_steps), 1),
        "final_transcript_tokens": toks(history),
    }, indent=2))
    print(json.dumps({
        "mode": "meko retrieval",
        "steps": len(meko_steps),
        "total_tokens": meko_total,
        "mean_per_step": round(meko_total / len(meko_steps), 1),
    }, indent=2))
    print(f"reduction: {100 * (1 - meko_total / base_total):.1f}%  ({base_total} -> {meko_total})")

    for name, total, n in (
        ("baseline transcript", base_total, len(base_steps)),
        ("meko retrieval", meko_total, len(meko_steps)),
    ):
        meko.call("track_token_usage", {
            "conversation_id": finder.conversation_id,
            "name": f"token measurement: {name} over {len(listings)} listings",
            "input_tokens": total,
            "output_tokens": 0,
            "model": "cl100k_base-proxy",
        })
    print("traces recorded")


if __name__ == "__main__":
    main()
