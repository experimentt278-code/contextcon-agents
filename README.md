# Three agents that share one memory, on Meko

ContextCon entry. A working multi-agent system where the agents do not pass context to each other: they write to, and read from, one Meko datapack.

## What it does

The job is the one this repo's author actually runs every hour: reading competition listings and deciding which are worth entering. That decision is normally re-derived from scratch, because each screening run forgets what the last one learned.

Three agents, each with its own Meko `agent_id`:

| Agent | Writes | Reads |
| --- | --- | --- |
| `finder` | one memory per listing: prize, deadline, submission count, slug | nothing |
| `judge` | a decision record answering four fixed questions, plus the reason | the finder's memories through `context_search` |
| `verifier` | what it could confirm about a decision | the judge's and the finder's records |

The point is the second column. `judge` never sees the finder's transcript, prompt or code path. It runs `context_search` against the shared datapack and gets the finder's memories back, then records its own reasoning as a memory the next agent can read.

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

## Measured

`measure_tokens.py` runs live listings from two real sources (Superteam Earn and Devpost) through both architectures and counts the prompt tokens each one would send, with tiktoken's `cl100k_base` as a documented proxy for any BPE tokenizer.

| listings | baseline: growing transcript | Meko retrieval | reduction | baseline mean/step | Meko mean/step |
| --- | --- | --- | --- | --- | --- |
| 10 | 15,351 | 5,534 | 64.0% | 512 | 185 |
| 20 | 50,676 | 9,886 | 80.5% | 845 | 165 |
| 33 | 123,413 | 16,344 | 86.8% | 1,247 | 165 |

That is the whole argument in one table. The transcript path hands every agent everything every time, so its per-step cost climbs with every listing added. Retrieval does not: it sits at roughly 165 tokens per step whether the datapack holds ten listings or thirty-three. The gap widens because the baseline is quadratic and retrieval is flat, and the numbers are measured, not modelled. Every run records its totals as Meko traces through `track_token_usage`.

`check_quality.py` is the other half of the claim, because a cheaper answer that is worse is not a saving. It runs the same 33 listings in pipeline order: the verifier refreshes any record that drifted from the live source, then the judge answers from what it retrieves, then both are compared with the values a transcript-passing agent would have read.

**32 of 33 identical.** The one difference is `hackstead`, which the judge cannot reach at all: ranked retrieval over a datapack this size does not surface that record within the limit the judge searches. It is a retrieval limit, not a wrong answer, and the fix is a deterministic lookup rather than a wider semantic search.

Earlier versions of this check found two real bugs, both now fixed and both worth more than a clean sweep would have been:

- The judge was matching its own decision records, which also contain the slug, instead of the finder's listing record. The matcher now requires the `Listing:` record and a memory-only fallback when the first ranked pass misses.
- The finder's idempotency check matched a slug as a substring anywhere in a retrieved memory, which is how `hackstead` was skipped in the first place. It now requires the record to end with its own `slug <slug>` tail. On a clean datapack that writes exactly 33 records and a second pass skips 30 of 33; the remaining three are the same ranked-retrieval limit.

Staleness has a policy now, not just a note: `Verifier.refresh()` compares a stored count against the live source and rewrites the record when they disagree, leaving a correction memory behind. Run against a freshly written datapack it refreshes zero records, which is the correct result and the one the previous version could not produce.

## Known issues

- Ranked retrieval is not a key lookup. Three of 33 records are not found on a second dedupe pass, and one listing is unreachable for the judge. The right fix is a deterministic key (paged `memory_get_all`, or a listing id stored where search can filter on it), not a bigger limit.
- Duplicates created during development were cleaned by deleting the finder's memories and rewriting them; `memory_delete_all` scoped by `agent_id` made that a one-line operation, which is worth knowing before a demo.

## Status

Working against the live Meko MCP server (3.2.4) and the live Superteam Earn API. Measured above. Next: the demo video under five minutes, and a wider listing set so the cost curve is shown rather than described.
