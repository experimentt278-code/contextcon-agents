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

`measure_tokens.py` runs the same six live listings through both architectures and counts the prompt tokens each one would send, with tiktoken's `cl100k_base` as a documented proxy for any BPE tokenizer.

| | baseline: one growing transcript | Meko retrieval |
| --- | --- | --- |
| steps | 18 | 18 |
| total prompt tokens | 6,980 | 2,659 |
| mean per step | 388 | 148 |
| reduction | | **61.9%** |

The shape matters more than the number. The transcript path hands every agent everything every time, so its cost grows with the square of the listing count. Retrieval stays flat: each agent pulls three memories whatever the datapack holds. Both runs recorded their totals as Meko traces through `track_token_usage`.

`check_quality.py` is the other half of the claim, because a cheaper answer that is worse is not a saving: it runs the same six listings and compares the Meko verdict against the one a transcript-reading agent would reach. **6 of 6 identical.**

That check found a real bug first. The judge was matching its own earlier decision records, which also contain the slug, instead of the finder's listing record, so one listing came back empty. The matcher now requires the `Listing:` record, and retrieval falls back to a memory-only search when the first ranked pass misses. That is the honest version of the story: shared memory is not free, it needs a retrieval rule that knows what it is looking for.

## Status

Working against the live Meko MCP server (3.2.4) and the live Superteam Earn API. Measured above. Next: the demo video under five minutes, and a wider listing set so the cost curve is shown rather than described.
