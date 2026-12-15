"""Both architectures must reach the same verdict, and the cache must stay fresh.

Order per listing, which is how the pipeline runs:
  1. verifier refreshes the stored record against the live source
  2. judge answers from what it retrieves
  3. compare with the values a transcript-passing agent would have read
"""
from __future__ import annotations

from agents import Finder, Judge, Verifier
from meko_client import MekoMCP


def main() -> None:
    meko = MekoMCP()
    meko.initialize()
    finder, judge, verifier = Finder("finder", meko), Judge("judge", meko), Verifier("verifier", meko)
    listings = finder.fetch()

    agree = 0
    refreshed = 0
    for item in listings:
        r = verifier.refresh(item)
        refreshed += bool(r.get("refreshed"))
        baseline = {
            "reward": item["reward"],
            "deadline": item["deadline"],
            "field": str(item["field_count"]),
        }
        verdict = judge.assess(item["slug"])
        meko_view = {k: str(verdict.get(k, "")) for k in baseline}
        same = baseline == meko_view
        agree += same
        if not same:
            print("DIFF", item["slug"][:45], "| baseline", baseline, "| meko", meko_view)
    print(f"{agree}/{len(listings)} identical verdicts, {refreshed} stale records refreshed first")


if __name__ == "__main__":
    main()
