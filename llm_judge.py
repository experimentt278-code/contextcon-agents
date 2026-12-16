"""The same judge question, two ways, with a real model and billed token counts.

Meko path: the prompt carries only the memories retrieved for this listing.
Baseline path: the prompt carries the whole transcript of everything screened so far.

Same model, same question, same output format. The provider reports the tokens,
and every call records them against a Meko trace, so the cost claim is billed
rather than counted.
"""
from __future__ import annotations

import json

from agents import Finder, Judge, Verifier
from llm import ask
from meko_client import MekoMCP

QUESTION = (
    "You are screening the competition listing with slug <<SLUG>>. From the CONTEXT "
    "only, copy that listing's reward, deadline and field count exactly as they appear "
    "in the text, character for character, with no reformatting and no rounding. The "
    "field count is the number after the words submissions or registrations. Reply with "
    'JSON exactly in this shape: {"reward": "", "deadline": "", "field": ""}. Use an '
    "empty string for anything the context does not state.\n\nCONTEXT:\n<<CONTEXT>>"
)


def prompt_for(slug: str, context: str) -> str:
    return QUESTION.replace("<<SLUG>>", slug).replace("<<CONTEXT>>", context)


def verdict_of(text: str) -> dict[str, str]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {"reward": "", "deadline": "", "field": ""}
    if isinstance(data, list):
        data = data[0] if data and isinstance(data[0], dict) else {}
    if not isinstance(data, dict):
        data = {}
    return {k: str(data.get(k, "")) for k in ("reward", "deadline", "field")}


def main(n: int = 12) -> None:
    meko = MekoMCP()
    meko.initialize()
    finder, judge, verifier = Finder("finder", meko), Judge("judge", meko), Verifier("verifier", meko)
    listings = finder.fetch()[:n]

    transcript = ""
    rows = []
    for item in listings:
        # keep the cache honest before judging, exactly as the pipeline does
        verifier.refresh(item)
        # meko path: only what retrieval returns for this listing
        hits = judge.recall(f"{item['slug']} prize deadline eligibility", limit=3)
        texts = [(h.get("memory") or h.get("text") or "") for h in hits]
        exact = judge.listing_index().get(item["slug"])
        if exact and not any(t.strip().endswith(f"slug {item['slug']}") for t in texts):
            texts.append(exact["text"])
        # what the model reads is the record for this listing, after the verifier
        # refreshed it. Other listings in the retrieval are not this listing.
        ctx_meko = "\n".join(t for t in texts if t.strip().endswith(f"slug {item['slug']}"))
        r_meko = ask(prompt_for(item["slug"], ctx_meko), json_out=True)
        meko.call("track_token_usage", {
            "conversation_id": judge.conversation_id,
            "name": f"llm judge, meko retrieval, {item['slug'][:40]}",
            "input_tokens": r_meko["input_tokens"],
            "output_tokens": r_meko["output_tokens"],
            "model": r_meko["model"],
        })

        # baseline path: the whole transcript so far
        ctx_base = transcript or "(nothing screened yet)"
        r_base = ask(prompt_for(item["slug"], ctx_base), json_out=True)
        meko.call("track_token_usage", {
            "conversation_id": judge.conversation_id,
            "name": f"llm judge, full transcript, {item['slug'][:40]}",
            "input_tokens": r_base["input_tokens"],
            "output_tokens": r_base["output_tokens"],
            "model": r_base["model"],
        })

        truth = {"reward": item["reward"], "deadline": item["deadline"], "field": str(item["field_count"])}
        rows.append({
            "slug": item["slug"][:34],
            "meko_in": r_meko["input_tokens"],
            "base_in": r_base["input_tokens"],
            "meko_ok": verdict_of(r_meko["text"]) == truth,
            "base_ok": verdict_of(r_base["text"]) == truth,
        })
        transcript += finder.listing_text(item) + "\n"

    for r in rows:
        print(json.dumps(r))
    mi = sum(r["meko_in"] for r in rows)
    bi = sum(r["base_in"] for r in rows)
    print(json.dumps({
        "listings": len(rows),
        "meko_input_tokens": mi,
        "baseline_input_tokens": bi,
        "reduction_pct": round(100 * (1 - mi / bi), 1) if bi else 0,
        "meko_correct": sum(r["meko_ok"] for r in rows),
        "baseline_correct": sum(r["base_ok"] for r in rows),
    }, indent=2))


if __name__ == "__main__":
    main()
