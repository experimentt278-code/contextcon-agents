"""Both architectures must reach the same verdict. This proves it on live data.

Baseline verdict: parsed from the shared transcript, which is what a
context-passing agent would read.
Meko verdict: what the judge returns after retrieving only matching memories.
"""
from __future__ import annotations

from agents import Finder, Judge
from meko_client import MekoMCP


def main() -> None:
    meko = MekoMCP()
    meko.initialize()
    finder, judge = Finder("finder", meko), Judge("judge", meko)
    listings = finder.fetch()
    finder.record(listings)

    agree = 0
    for item in listings:
        baseline = {
            "reward": f"{item['rewardAmount']} {item['token']}",
            "deadline": item["deadline"][:10],
            "submissions": str(item["_count"]["Submission"]),
        }
        verdict = judge.assess(item["slug"])
        meko_view = {k: str(verdict.get(k, "")) for k in baseline}
        same = baseline == meko_view
        agree += same
        print(("OK  " if same else "DIFF"), item["slug"][:50], baseline if not same else "", meko_view if not same else "")
    print(f"{agree}/{len(listings)} identical verdicts")


if __name__ == "__main__":
    main()
