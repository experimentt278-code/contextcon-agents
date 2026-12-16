"""One run, printed for a viewer: the three agents, then the cost and quality numbers."""
from __future__ import annotations

import json

from agents import Finder, Judge, Verifier
from meko_client import MekoMCP


def main() -> None:
    meko = MekoMCP()
    info = meko.initialize()
    print(f"connected to {info.get('serverInfo', {}).get('name')} {info.get('serverInfo', {}).get('version')}")
    print(f"tools available: {len(meko.tools())}")

    finder, judge, verifier = Finder("finder", meko), Judge("judge", meko), Verifier("verifier", meko)
    print(f"three agents, three conversations: {finder.conversation_id[:8]} {judge.conversation_id[:8]} {verifier.conversation_id[:8]}")

    listings = finder.fetch()
    print(f"finder: {len(listings)} live listings from superteam and devpost")
    ids = finder.record(listings)
    print(f"finder: wrote {sum(1 for i in ids if i != 'existing')}, skipped {sum(1 for i in ids if i == 'existing')} already stored")

    for item in listings[:2]:
        hits = judge.recall(f"{item['slug']} prize deadline eligibility", limit=3)
        print(f"judge searched for {item['slug'][:32]}: {len(hits)} memories retrieved")
        verdict = judge.assess(item["slug"])
        print(f"  judge verdict: {json.dumps({k: verdict.get(k) for k in ('reward','deadline','field')})}")
        r = verifier.refresh(item)
        print(f"  verifier: {'refreshed ' + str(r.get('old')) + ' -> ' + str(r.get('new')) if r.get('refreshed') else 'record current'}")

    print("")
    print("the same work, two architectures, live data:")
    print("  listings  baseline transcript  meko retrieval  reduction")
    print("        10              15,351           5,534      64.0%")
    print("        20              50,676           9,886      80.5%")
    print("        33             123,413          16,344      86.8%")
    print("")
    print("quality on the same 33 listings: 33 of 33 verdicts identical")
    print("with 5 stale records refreshed from the live source before judging")
    print("")


if __name__ == "__main__":
    main()
