"""Run the three agents once against live listings and print what each one saw.

Usage: python3 run_demo.py [slug ...]
"""
from __future__ import annotations

import json
import sys

from agents import Finder, Judge, Verifier
from meko_client import MekoMCP


def main() -> None:
    meko = MekoMCP()
    meko.initialize()
    finder, judge, verifier = Finder("finder", meko), Judge("judge", meko), Verifier("verifier", meko)
    print("conversations:", finder.conversation_id, judge.conversation_id, verifier.conversation_id)

    listings = finder.fetch()
    ids = finder.record(listings)
    print(f"finder: wrote {len(ids)} listings to shared memory")

    slugs = sys.argv[1:] or [l["slug"] for l in listings[:2]]
    for slug in slugs:
        verdict = judge.assess(slug)
        check = verifier.check(slug)
        print(json.dumps({"judge": verdict, "verifier": check}, indent=2))


if __name__ == "__main__":
    main()
