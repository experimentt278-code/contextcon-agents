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

## Status

Working against the live Meko MCP server (3.2.4) and the live Superteam Earn API. Next: measure the token cost of the shared-memory path against a baseline that passes the full history between agents, and record both as Meko traces.
