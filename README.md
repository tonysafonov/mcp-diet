# mcp-diet

**How much of your agent's context does your MCP server eat — and how much of that does it need?**

An agent skill that measures what an MCP server costs an agent (tool definitions loaded every session, answers that flood the window, missing instructions that hide it from tool search), cuts it with patterns that have numbers behind them, and proves the slimmer server still works by running real tasks through Claude Code.

Built while slimming Yandex Tracker's MCP server from the official **71 tools / ~24.8k tokens** of definitions to **9 tools / ~1.2k tokens**, with answers 1.4–30× smaller and the same tasks passing. The result is published as [yandex-tracker-mcp-lite](https://github.com/tonysafonov/yandex-tracker-mcp-lite); [the case study](#case-yandex-tracker-71-tools-to-9) is below.

`mcp-builder` builds servers. `mcp-diet` measures and slims them.

## Install

**Claude Code**

```bash
claude plugin marketplace add tonysafonov/skills
claude plugin install mcp-diet@tonysafonov
```

Then run `/mcp-diet:mcp-diet`, or ask in plain words ("my MCP eats tokens"). Claude Code prefixes plugin
commands with the plugin name.

**Updates:** Claude Code starts third-party marketplaces with auto-update off. Turn it on in `/plugin` →
Marketplaces → tonysafonov → Enable auto-update, or update by hand with `claude plugin update mcp-diet@tonysafonov`.

**Any agent that reads `SKILL.md`** (Codex, Cursor, others): copy `skills/mcp-diet/` into the agent's skills folder, or point the agent at `skills/mcp-diet/SKILL.md`.

The scripts need only Python 3.10+ (standard library). `agent_run.py` needs the `claude` CLI.

## What it does

1. **Measure.** `measure.py` connects to one or many servers from an ordinary `mcpServers` config (stdio or HTTP, secrets as `${VAR}`) and reports:
   - tool definitions as the model sees them (name + description + input schema) vs the whole `tools/list` — output schemas don't reach the model and are reported separately
   - the heaviest tools and why: description vs schema, auto-generated `title` keys, nullable unions
   - server instructions, and whether they pass Claude Code's 4,096-character cut
   - warnings: no instructions, no read-only annotations, output schemas bigger than everything else
   - answer sizes for the same questions across servers
   - exact token counts when `ANTHROPIC_API_KEY` is set, estimates otherwise
2. **Diagnose.** Match the numbers to causes: one tool per endpoint, manuals inside descriptions, raw API objects in answers, SDK schema noise, unbounded inputs.
3. **Slim.** Workflow tools + one escape hatch, help text moved into errors, references collapsed to names, compact answers, instructions written for tool search, honest annotations. Re-measure after every change.
4. **Verify.** `agent_run.py` runs tasks through real Claude Code with only that server connected and reports tool calls, errors, tokens and cost — with and without tool search.
5. **Report.** Before → after, every claim with its number, trade-offs stated.

## Example

```bash
python3 skills/mcp-diet/scripts/measure.py --config servers.json --cases cases.json
```

```
## official
71 tools | tools/list 84,684 chars | seen by the model 81,761 chars ≈ 24,776 tokens
instructions: 0 chars — none (tool search has only tool names to go on)
  ! no server instructions: with tool search the model sees only tool names
heaviest tools (chars | description | schema | titles | nullable unions | params):
   7,655  search_issues                     2,974   4,650    0    0   23

## aikts
55 tools | tools/list 200,864 chars | seen by the model 68,226 chars ≈ 20,675 tokens
output schemas: 127,812 chars (in tools/list, not sent to the model)
  ! instructions are 4,961 chars; Claude Code cuts them at 4,096
  ! 269 auto-generated 'title' keys in input schemas (pydantic noise the model doesn't need)

## lite
9 tools | tools/list 4,355 chars | seen by the model 4,044 chars ≈ 1,225 tokens

## answers (characters returned)
| question | lite | official | aikts |
|---|---|---|---|
| read an issue | 511 | 707 | 2,561 |
| search a queue | 1,196 | 4,533 | 37,823 |
```

```bash
python3 skills/mcp-diet/scripts/agent_run.py --config servers.json --server lite \
  --task "Какие задачи в трекере сейчас в статусе Новый и кто их исполнитель?"
```

```
  mcp__lite__search_issues {"query": "Status: \"Новый\"", "limit": 100} -> 365 chars
  turns 3 | tokens in 72,414 out 408 | $0.213 | 1 server calls, 0 errors
```

## Why it exists

- **Definitions are paid on every request** in clients that load tools up front, and searched over in clients that don't. A 71-tool server costs ~25k tokens before the user says anything.
- **Answers are the cost nobody measures.** The same 12-issue search returned 918 characters from one server and 27,785 from another.
- **Tool search changed the rules.** With Claude Code's tool search only tool names and server instructions load up front — and the most popular servers ship no instructions, or instructions past the cut-off.
- **"Smaller" is not "better" until an agent proves it.** Every change here is checked by real runs, not just unit tests.

## Case: Yandex Tracker, 71 tools to 9

[yandex-tracker-mcp-lite](https://github.com/tonysafonov/yandex-tracker-mcp-lite) is the server this skill came out of. Install it with `uvx yandex-tracker-mcp-lite setup`. It was measured on one organisation on 2026-11-08 against the official server (`mcp.tracker.yandex.net`) and the most popular community server, [aikts/yandex-tracker-mcp](https://github.com/aikts/yandex-tracker-mcp).

**Tool definitions** (what the model sees in every session; tokens estimated at 3.3 characters per token):

| | tools | ≈ tokens | server instructions |
|---|---|---|---|
| official | 71 | 24,776 | none |
| aikts | 55 | 20,675 | 4,961 chars, past Claude Code's 4,096 cut |
| **lite** | **9** | **1,225** | 355 chars |

**Answers** (characters returned for the same question):

| question | official | aikts | lite |
|---|---|---|---|
| read an issue | 707 | 2,561 | 511 |
| issue + last 5 comments | 1,454 | 4,000 (2 calls) | 691 |
| search a queue (12 issues) | 3,537 | 27,785 | 918 |
| available transitions | 1,022 | 210 | 31 |

**What made the difference:** 8 workflow tools plus one `call_api` escape hatch for the rest of the API; `get_issue` returns comments, attachments and history in one call; query-language help appears only when a query fails; references are collapsed to display names and answers are compact; the server instructions name the product in Russian and English so tool search finds it; pydantic `title` keys and nullable unions are stripped from schemas.

**Agent check:** `claude -p` with only the lite server and a Russian request ("Что у меня сейчас открыто в трекере? Какая из открытых задач самая старая, и есть ли в ней комментарии?"). Tool search found the server: 3 tool calls, no errors, correct answer, $0.24.

Full numbers and the trade-offs left open: [case-yandex-tracker.md](skills/mcp-diet/references/case-yandex-tracker.md). A second case, a config-only diet for Google's chrome-devtools-mcp (where screenshots and snapshots, not definitions, were the cost): [case-chrome-devtools.md](skills/mcp-diet/references/case-chrome-devtools.md).

## References in the skill

- [patterns.md](skills/mcp-diet/references/patterns.md) — slimming patterns with evidence and where they backfire
- [clients.md](skills/mcp-diet/references/clients.md) — tool search, cut-offs, result limits, annotations in Claude Code; claude.ai and other clients
- [sdk-notes.md](skills/mcp-diet/references/sdk-notes.md) — Python `mcp` 1.x/2.x and TypeScript specifics
- [verify.md](skills/mcp-diet/references/verify.md) — agent runs, eval sets, regressions
- [case-yandex-tracker.md](skills/mcp-diet/references/case-yandex-tracker.md) — the full worked example
- [case-chrome-devtools.md](skills/mcp-diet/references/case-chrome-devtools.md) — slimming a server you don't own, through flags and client config

Part of [tonysafonov/skills](https://github.com/tonysafonov/skills): agent skills that measure before they claim.

## License

MIT
