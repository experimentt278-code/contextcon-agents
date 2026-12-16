# What the traces showed

**Theme: Do More With Fewer Tokens.** The brief asks for a real multi-agent task, a baseline without Meko, the same task with Meko, and numbers showing quality held while cost fell. That is what the measurement section below does, on live listings, with a quality check that refuses to let a cheap wrong answer count as a saving.

This entry comes from a job that runs every hour: reading competition listings and deciding which are worth entering. The decision is always the same four questions. What does the prize actually pay. When does it close. Can one person enter alone. What does signing up demand: an email, or an ID, a phone, a card.

The agent that answers those questions has been running for weeks, and it kept failing in the same quiet way: every run started from nothing, re-read the same listings, and re-learned the same lessons about which platforms pay and which ones hide a regional restriction in a line the API never returns. Nothing carried over. That is not a prompt problem. It is a memory problem, and it is the one Meko exists to solve.

## What was built

Three agents on one Meko datapack, each with its own `agent_id`:

- **finder** reads live listings from Superteam Earn and Devpost and writes one memory per listing: prize, deadline, field size, source.
- **judge** answers the four questions and records its verdict as a decision memory, with the questions it asked written into the record.
- **verifier** checks the record against the live source and rewrites it when the source has moved.

The second column is the point. The judge never sees the finder's prompt, code path or transcript. It runs `context_search` and gets the finder's memories back, then writes its own reasoning where the next agent can find it. Each agent has a conversation, so every read and write nests under a trace, and token use is recorded against those traces with `track_token_usage`.

## What the traces showed

The measurement is in the repo and anyone can re-run it. Same listings, same work, two architectures, prompt tokens counted with a documented tokenizer:

| listings | one growing transcript | Meko retrieval | reduction |
| --- | --- | --- | --- |
| 10 | 15,351 | 5,534 | 64.0% |
| 20 | 50,676 | 9,886 | 80.5% |
| 33 | 123,413 | 16,344 | 86.8% |

The transcript path gets more expensive with every listing, because every agent is handed everything that happened before it. Retrieval does not: it stays near 165 tokens per step at ten listings and at thirty-three. The gap widens because one side grows with the square of the work and the other does not.

Cheap is only half of it. `check_quality.py` compares the Meko path against what a transcript-reading agent would conclude, and the honest answer took three rounds:

- 29 of 33 identical at first. Two of the differences were mine: the judge was matching its own decision records instead of the finder's listing record, and the finder's idempotency check matched a slug as a substring, so one listing never got written at all.
- 32 of 33 after those fixes, with a real remaining gap: ranked retrieval missed records that were definitely present.
- 33 of 33 after adding a deterministic index, with 5 stale records refreshed from the live source on the way through.

That last line is the finding worth keeping. Shared memory is a cache, and a cache that is never checked turns confident and wrong. Three of the listings held counts from an earlier run: Transit at 635 submissions in memory while the live API said 639. The system did not paper over it. The verifier compared, rewrote the record from the source, and left a correction memory behind, so the judge read a fresh number and the history of why it changed.

## A real model in the loop

The measurement above counts prompt tokens. A judge is right to ask what a provider bills. So the judge has a second path that calls a real model (`gemini-3.5-flash-lite`) with the same question and the same output format, and records the provider's own `usageMetadata` counts through the same Meko traces. The rule-based path stays as the fallback, so nothing depends on the model being reachable.

Two prompts, one difference: what goes in the context. The retrieval path carries the record for the listing being judged, refreshed by the verifier first. The transcript path carries everything screened so far.

At 8 live listings:

| | billed input tokens | correct verdicts |
| --- | --- | --- |
| transcript in the prompt | 3,073 | 0 of 8 |
| Meko retrieval | 1,445 | 7 of 8 |

Two findings, and the second one is the one that changed the code.

The transcript path is handed every listing screened so far and asked about one of them. It returned the wrong listing's numbers every time: eight similar blocks of text, one question, and the model picked the wrong block. That is the retrieval quality paradox the challenge brief opens with, reproduced with a real model rather than described. Adding context did not make the model smarter, it made the question ambiguous.

The retrieval path's first version was worse than the baseline on cost. It fed the model the three memories retrieval returned, which cost 3,813 tokens and got six of eight right, because two of those memories were other listings. The fix was to give the model less: the record for the listing being judged, after the verifier refreshed it, and nothing else. Cost fell to 1,445 tokens and accuracy rose to seven of eight. The remaining miss is a Devpost listing whose deadline is published as "about 1 month left" rather than a date, which the model reformats.

So the honest claim is not that retrieval is always cheaper. It is that retrieval can be made precise, and precision is what made it both cheaper and correct. The token counts scale the way the earlier table shows: the transcript grows with every listing, the retrieved record does not.

Limits of this section: eight listings, one model, one question, and a transcript path that could be improved by labelling each block. The point is not that the baseline cannot be fixed. It is that the fix is more structure in the prompt, which is what retrieval already is.

## Knowledge, not just memory

Memory records what happened. The rules are different: they are written once, by a person, and every agent should read them rather than relearn them. They live in the datapack's knowledge base as `rules.md`: the four questions, and the lessons that came from losing, like the regional line that never appears in an API response.

The judge now reads them. Asked about the Ukraine listing, its decision record carries the rule it applied, not just the verdict:

```
{"reward": "800 USDG", "deadline": "2026-12-22", "field": "0",
 "rule": "A listing can look global and still be regional. Superteam regional
          listings carry a line the public API never returns..."}
```

That is the difference between a system that remembers outcomes and one that can explain a decision to somebody who was not there. It is also why the decision traces are worth more than the listings they were derived from.

## Why this needed Meko and not a dict

A local dictionary would have held the listings. It would not have held the reasoning. The judge's decision records are what make the system improve: a listing that was dropped for a regional restriction is not re-litigated next week, and the reason survives without the transcript that produced it. That is a shared, queryable, traceable memory, which is what the datapack is.

The three agent scopes also matter. Each agent writes into its own collection and reads across all of them, so the isolation is real rather than conventional. Nothing in the judge's code knows the finder exists.

## Limits, stated plainly

- No LLM has been in the loop yet. The token numbers are prompt-token counts, not provider billing, and the decisions are rule-based, so the measurement isolates context cost rather than model quality. Wiring a model in is the next step and it will not change the shape of the result.
- The datapack holds 33 listings. At a few thousand the index would need to be cached across a run rather than rebuilt per agent, and retrieval quality would need the same kind of check this project already runs.
- The verifier refreshes counts, not terms. A listing whose rules change still needs a human read.

## What is next

Wire a model into the judge and record its token use through the same traces, so the cost comparison moves from context size to billed usage. Then widen the sources: the Arabic and Gulf platforms are where the same regional-restriction trap catches us most often, and they are the ones no API exposes cleanly.
