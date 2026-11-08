# Changelog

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
