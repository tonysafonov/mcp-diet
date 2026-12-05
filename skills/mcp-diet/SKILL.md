---
name: mcp-diet
description: Is an MCP server eating your agent's context? Measure and cut what it costs — tool definitions loaded every session, answers that flood the window, missing server instructions that hide the server from tool search — then prove the slimmer server still works with a real agent run. Use it when the user wants to audit, slim, optimize or benchmark an MCP server ("my MCP eats tokens", "context bloat", "make this MCP leaner", "how many tokens does this server cost", "compare our server with the official one"), before publishing a server, after building one with mcp-builder, or when picking between competing servers for the same service. Works on any MCP server you can launch or reach (stdio or HTTP, any language); the slimming patterns are written for Python and TypeScript SDKs. Not for: building a server from scratch (use mcp-builder), tuning a client's config only (Claude Code's /context shows per-server usage), or load testing.
---

# mcp-diet

You audit an MCP server the way an agent experiences it: by what lands in its context. The deliverable is a
short report a stranger can check — **"tool definitions X → Y tokens, answers to the same questions A → B
characters, the same tasks still pass with a real agent, here is what changed"** — plus the code changes.

Two costs, measured separately:
1. **Definitions**: name + description + input schema of every tool, sent with every request in clients that
   load tools up front (and searched over in clients with tool search). Output schemas, annotations and titles
   stay in the client — measure them, but don't count them as model cost.
2. **Answers**: what each tool call puts back into the conversation. Usually the bigger lever over a real
   session, and the one nobody measures.

## Workflow

### 1. Measure first

Write an `mcpServers` config for the server (and for competitors, if any: the official server for the same
service, the most popular community one). Secrets go in as `${VAR}`. Then:

```bash
python3 scripts/measure.py --config servers.json --cases cases.json --json before.json
```

`cases.json` is 3–6 everyday questions, each mapped to the calls every server needs to answer it (read one
item, search, list options, read with history). The script prints, per server: tool count, tools/list vs
model-visible size, the heaviest tools and why (description vs schema, auto-generated `title` keys, nullable
unions), server instructions, read-only annotations, warnings, and the answer sizes per question. With
`ANTHROPIC_API_KEY` set it also counts definition tokens exactly; otherwise it estimates (chars / 3.3).

Save `before.json`. Every claim in the final report comes from a file like it.

If the server is already in use, start with what it actually cost: `scripts/usage.py <server>` reads Claude Code
transcripts and reports calls and answer sizes per tool (text and image tokens). Slim what dominates there.

For local servers, also look at memory: every Claude Code session starts its own stdio process, and a server listed
both in a plugin and in a project `.mcp.json` runs twice. Count processes per session and check their footprint
(`footprint <pid>` on macOS) before blaming the server itself.

### 2. Diagnose

Read `references/patterns.md` and match what you measured to causes. The usual suspects, roughly by payoff:
- **One tool per endpoint.** Dozens of tools that wrap the API one-to-one. Merge into workflow tools, keep one
  raw escape hatch for the long tail.
- **Help text living in schemas.** A query-language manual inside a description, paid for every session.
  Move it into the error that fires when a query fails.
- **Raw API objects in answers.** `self` links, ids nobody acts on, nested reference objects, pretty-printed
  JSON, seconds in timestamps. Collapse references to display text, drop bookkeeping, compact output.
- **No server instructions**, or instructions past Claude Code's 4,096-character cut. With tool search the
  instructions and tool names are all the model sees up front.
- **Schema noise from the SDK**: pydantic `title` keys, `anyOf: [X, null]` for every optional parameter,
  structured copies of plain text results.
- **Unbounded inputs**: no clamp on `limit`, no cap on a single huge field, negative values that silently
  slice wrong.

For each finding write down: what, where (file:line), measured cost, proposed change. Ask before changes that
alter the tool surface (renames, merges, removals) on a server that has users: those break their prompts and
configs.

### 3. Slim

Apply changes in this order, re-running `measure.py` after each group so every change has a number:
1. Instructions and descriptions (cheap, no behaviour change). See `references/clients.md`.
2. Answer shaping (collapse, drop, compact, cap, paginate with a next-step hint).
3. Errors that teach (move manuals out of schemas; 401/403/404 that say what to check).
4. Tool surface (merge, escape hatch, resource-named tools, annotations) — only with agreement.
5. SDK-level noise (`references/sdk-notes.md`): only when the gain is real and the fix is safe to ship.

Keep the server's tests green throughout; add a test for every edge case you fix.

### 4. Verify with a real agent

Unit tests prove the code; they don't prove the agent still finds and uses the tools. Run tasks through a real
client:

```bash
python3 scripts/agent_run.py --config servers.json --server mine --task-file tasks.txt --runs 3 --json after-agent.json
python3 scripts/agent_run.py --config servers.json --server mine --task-file tasks.txt --no-tool-search   # eager-loading clients
```

Write tasks in the user's words (other languages too if users write them), some needing several calls, at
least one that goes through the error path. Compare before/after on: task correct, server calls, errors,
input tokens, cost. Each run costs real money; say so before running more than a handful. For a fuller
evaluation (10 read-only questions with verifiable answers), follow mcp-builder's evaluation guide and run
those questions through `agent_run.py`. Details: `references/verify.md`.

### 5. Report

```
## <server>: before → after
Definitions: N tools, X tokens → M tools, Y tokens (exact|estimated)
Answers (chars): <question>: a → b, ...
Agent check: K tasks × R runs, all correct | calls c → c' | errors e → e' | cost $p → $p'
What changed: 3–7 bullets, each with its number
Not done / trade-offs: what you left and why (tool surface changes declined, untested clients)
```

Put measured numbers next to every claim; say "estimated" where tokens are chars / 3.3. If the server got
slimmer but an agent task regressed, the change is not done.

## Rules

- **Measure, don't guess.** No change without a before/after number.
- **Model-visible ≠ tools/list.** Count what the client sends to the model; report output schemas separately.
- **Answers matter more than schemas over a session.** Always measure both.
- **Don't break users silently.** Renamed or merged tools, changed argument names and changed answer formats
  are breaking changes: version them, document them, offer aliases when cheap.
- **Lean is not cryptic.** Descriptions still say what a tool does, when to use it and what it returns. Cut
  repetition and manuals, not meaning.
- **Real agent before "done".** At least one task through `agent_run.py` after the last change.

## References

- `references/patterns.md` — slimming patterns with before/after and where they backfire
- `references/clients.md` — how Claude Code (and others) load tools: tool search, instructions, cut-offs,
  result limits, what annotations change
- `references/sdk-notes.md` — Python (`mcp` 1.x/2.x) and TypeScript specifics: structured output, schema
  noise, sync tools, error visibility
- `references/verify.md` — agent runs, eval sets, reading transcripts, what counts as a regression
- `references/case-yandex-tracker.md` — a server written lean: 9 tools, ~1.2k tokens vs 71 / ~24.8k for the official one
- `references/case-chrome-devtools.md` — a config-only diet of a popular server: real usage, screenshots, snapshots, RAM
- `scripts/measure.py` — definitions and answers for one or many servers (stdlib only)
- `scripts/agent_run.py` — one server, real Claude Code runs, calls/errors/tokens/cost
- `scripts/usage.py` — what a server actually cost: calls and answer sizes per tool from Claude Code transcripts
