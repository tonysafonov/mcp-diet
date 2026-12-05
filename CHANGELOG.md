# Changelog

## 0.2.1 — 2026-12-05

- The skill description now opens with the question it answers, so it reads well in the `/` menu.

## 0.2.0 — 2026-12-05

First public release on GitHub.

- `scripts/usage.py`: what a server's answers actually cost, read from Claude Code transcripts.
- `scripts/measure.py`: counts image tokens the way Claude resizes them.
- Second case: a config-only diet for chrome-devtools-mcp (screenshots, snapshots, RAM).
- README: the Yandex Tracker case with its numbers and a link to the published server.

## 0.1.0 — 2026-11-08

First release.

- `SKILL.md`: measure → diagnose → slim → verify with a real agent → report.
- `scripts/measure.py` (stdlib only): tool definitions as the model sees them vs `tools/list`, heaviest tools and
  why, server instructions, warnings, answer sizes for the same questions across servers, exact token counts with
  `ANTHROPIC_API_KEY`.
- `scripts/agent_run.py`: one server, real Claude Code runs, tool calls, errors, tokens, cost; with or without tool
  search.
- References: slimming patterns, how clients load and limit tools, SDK notes (Python 1.x/2.x, TypeScript),
  verification, and the Yandex Tracker case (71 tools → 9, ~24.8k → ~1.2k tokens).
