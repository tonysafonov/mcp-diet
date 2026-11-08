# mcp-diet

**How much of your agent's context does your MCP server eat — and how much of that does it need?**

An agent skill that measures what an MCP server costs an agent (tool definitions loaded every session, answers that flood the window, missing instructions that hide it from tool search), cuts it with patterns that have numbers behind them, and proves the slimmer server still works by running real tasks through Claude Code.

Built while slimming a Yandex Tracker server from the official **71 tools / ~24.8k tokens** of definitions to **9 tools / ~1.2k tokens**, with answers 1.4–30× smaller and the same tasks passing. [The case study](skills/mcp-diet/references/case-yandex-tracker.md).

`mcp-builder` builds servers. `mcp-diet` measures and slims them.

## Install

**Claude Code**

```bash
claude plugin marketplace add tonysafonov/skills
claude plugin install mcp-diet@tonysafonov
```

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
- **Answers are the cost nobody measures.** The same 12-issue search returned 918 characters from one server and 37,823 from another.
- **Tool search changed the rules.** With Claude Code's tool search only tool names and server instructions load up front — and the most popular servers ship no instructions, or instructions past the cut-off.
- **"Smaller" is not "better" until an agent proves it.** Every change here is checked by real runs, not just unit tests.

## References in the skill

- [patterns.md](skills/mcp-diet/references/patterns.md) — slimming patterns with evidence and where they backfire
- [clients.md](skills/mcp-diet/references/clients.md) — tool search, cut-offs, result limits, annotations in Claude Code; claude.ai and other clients
- [sdk-notes.md](skills/mcp-diet/references/sdk-notes.md) — Python `mcp` 1.x/2.x and TypeScript specifics
- [verify.md](skills/mcp-diet/references/verify.md) — agent runs, eval sets, regressions
- [case-yandex-tracker.md](skills/mcp-diet/references/case-yandex-tracker.md) — the full worked example

## License

MIT
