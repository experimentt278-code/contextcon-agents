# Three agents that share one memory, on Meko

ContextCon entry. A working multi-agent system where the agents do not pass context to each other: they write to, and read from, one Meko datapack.

## The story

The submission writeup, including what the traces showed and what the checks caught: [WRITEUP.md](WRITEUP.md).

## What it does

The job is the one this repo's author actually runs every hour: reading competition listings and deciding which are worth entering. That decision is normally re-derived from scratch, because each screening run forgets what the last one learned.

Three agents, each with its own Meko `agent_id`:

| Agent | Writes | Reads |
| --- | --- | --- |
| `finder` | one memory per listing: prize, deadline, submission count, slug | nothing |
| `judge` | a decision record answering four fixed questions, plus the reason | the finder's memories through `context_search` |
| `verifier` | what it could confirm about a decision | the judge's and the finder's records |

The point is the second column. `judge` never sees the finder's transcript, prompt or code path. It runs `context_search` against the shared datapack and gets the finder's memories back, then records its own reasoning as a memory the next agent can read.

## Demo

[Watch the demo](https://experimentt278-code.github.io/contextcon-agents/demo.html) - 21 seconds, plays in the browser, one live run: the connection, the three agents, the judge reading another agent's memory, and the measured numbers. The file itself is `contextcon-demo.mp4` in this repo, and `render_demo.py` generates it from the run's own output. Nothing in it is staged.

## Run it

```bash
cp .env.example .env      # then put your Meko MCP URL and API key in it
python3 run_demo.py       # screens the first two live listings
python3 run_demo.py <slug> <slug>
```

No third-party dependencies. Python 3.10+, standard library only.

Get the API key in the Meko portal: Settings, API Keys, Generate API key. The MCP endpoint is `https://mcp.mekodata.ai/mcp`.

## What it prints

```
conversations: 6a05849d... bcc445e2... 7147f3cd...
finder: wrote 6 listings to shared memory
{
  "judge": {
    "slug": "multihopper-build-and-route-challenge-...",
    "found": true,
    "hits": 8,
    "reward": "5000 USDC",
    "deadline": "2027-01-11",
    "submissions": "107"
  },
  "verifier": {
    "slug": "...",
    "saw": 8,
    "sources": ["conversation", "memory"]
  }
}
```

`hits: 8` for the judge is the whole claim: those memories were written by a different agent under a different `agent_id`.

## Meko surface used

- `conversation_create` per agent, so every read and write is nested under a trace
- `memory_add` for what each agent learned, with `agent_id` deciding the collection
- `context_search` for cross-agent retrieval, which is what replaces passing context around
- `track_token_usage` (in `meko_client.py`) for the cost side

## Files

- `meko_client.py` - MCP client over streamable HTTP, JSON-RPC, urllib only
- `agents.py` - the three agents and the listing source
- `run_demo.py` - one run, printed
- `demo.py` - the run shown in the video
- `render_demo.py` - turns a captured run into the mp4, frames generated with PIL and encoded with ffmpeg
- `llm.py` - one model call, standard library only, returns the provider's own token counts
- `llm_judge.py` - the same question through both architectures with a real model, billed tokens recorded as Meko traces

## Measured

`measure_tokens.py` runs live listings from two real sources (Superteam Earn and Devpost) through both architectures and counts the prompt tokens each one would send, with tiktoken's `cl100k_base` as a documented proxy for any BPE tokenizer.

| listings | baseline: growing transcript | Meko retrieval | reduction | baseline mean/step | Meko mean/step |
| --- | --- | --- | --- | --- | --- |
| 10 | 15,351 | 5,534 | 64.0% | 512 | 185 |
| 20 | 50,676 | 9,886 | 80.5% | 845 | 165 |
| 33 | 123,413 | 16,344 | 86.8% | 1,247 | 165 |

That is the whole argument in one table. The transcript path hands every agent everything every time, so its per-step cost climbs with every listing added. Retrieval does not: it sits at roughly 165 tokens per step whether the datapack holds ten listings or thirty-three. The gap widens because the baseline is quadratic and retrieval is flat, and the numbers are measured, not modelled. Every run records its totals as Meko traces through `track_token_usage`.

`check_quality.py` is the other half of the claim, because a cheaper answer that is worse is not a saving. It runs the same 33 listings in pipeline order: the verifier refreshes any record that drifted from the live source, the judge answers from what it retrieves, and both are compared with the values a transcript-passing agent would have read.

**33 of 33 identical, with 5 stale records refreshed on the way through.** The 5 are the interesting part: those records held counts from an earlier run (Transit at 635 when the live API said 639, and four others), and the verifier rewrote them from the live source before the judge read them. The cache is allowed to be old, not to stay old.

Getting there took three fixes, each found by a check rather than by reading the code:

- The judge matched its own decision records, which also contain the slug, instead of the finder's listing record. It now requires the `Listing:` record.
- The finder's idempotency check matched a slug as a substring anywhere in a retrieved memory, which is how `hackstead` was skipped. It now uses an exact index (below).
- Writes and corrections depended on ranked retrieval, which missed records that were definitely present: 3 of 33 on a second pass, and one listing the judge could never reach. `listing_index()` now pages the datapack once, keys every record by its own `slug` tail, and caches it. Writes and refreshes use that; the judge still searches with `context_search` first and falls back to the index, so retrieval is what answers and the index is the guard.

After the fix: a second record pass writes 0 and skips 33, in about four seconds instead of thirty, and the judge answers all 33 correctly.

## Known issues

- The judge starts from ranked retrieval, so a miss costs one extra paged read of the datapack. At 33 listings that is invisible; at a few thousand the index would need to be cached across a run rather than per agent.
- Nothing here has been run against a real LLM yet. The token numbers are prompt-token counts, not provider billing, and the decisions are rule-based, so the comparison isolates context cost rather than model quality. That is the honest scope of the measurement.

## Status

Working against the live Meko MCP server (3.2.4), Superteam Earn and Devpost. Measured above. Next: the demo video under five minutes.
