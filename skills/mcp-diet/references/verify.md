# Verifying a slimmer server

Smaller is only better if agents still succeed. Three layers, cheapest first.

## 1. Server tests

Unit tests with the upstream mocked (Python v2: `Client(mcp)` in memory + `httpx.MockTransport`), plus one live
round trip against a sandbox (create → comment → update → transition → link → read back → close). Add a test
for every edge case the diet touched: clamped inputs, capped fields, error hints, read-only mode.

## 2. Agent runs (`scripts/agent_run.py`)

Real Claude Code, only this server connected (`--strict-mcp-config`).

**Tasks.** 5–10, in users' words (and languages):
- one-call lookups ("what's DEV-12 about?")
- multi-call jobs ("what's assigned to me, which is oldest, any comments?")
- a write in a sandbox ("move DEV-12 to In progress and assign it to me")
- an error path (a malformed query, a missing item)
- one that needs the escape hatch, if there is one

**Compare before/after** on the same tasks: answer correct, server calls, errors, input tokens, cost, turns.
Run each task 3 times when deciding; agents vary. Also run once with `--no-tool-search` to see the eager-loading
cost.

**Read the transcripts**, not just the numbers: wrong tool picked first, retries after errors, a tool search
query that missed, the model asking for ids it should have had. These point at descriptions and answer shapes.

**Regression** = a task that passed before fails after, or needs more calls/errors on average. Fix or revert.

## 3. Eval set (when it matters)

For a published server, follow mcp-builder's evaluation guide (10 read-only, independent, verifiable
questions on stable data) and run them through `agent_run.py` before and after. Report accuracy next to
tokens and cost.

## Costs

A one-call task on Claude Code is roughly $0.2 (most of it the client's own system prompt). 5 tasks × 3 runs ×
2 versions ≈ $5–10. Say so before running.
