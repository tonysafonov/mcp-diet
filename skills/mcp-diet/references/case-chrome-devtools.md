# Case: chrome-devtools-mcp — a config-only diet

Server: [chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp) 1.10.1 (Google), used heavily
by one developer through Claude Code. No fork: everything here is flags and client config. Measured 2026-11-08 on
macOS with `measure.py`, `usage.py` and `agent_run.py`.

## 1. What it actually cost (`usage.py`, ~7 weeks of transcripts)

8,265 calls, ≈ 2.74M tokens of answers:

| tool | calls | text p50 / p90 / max | images | ≈ tokens | share |
|---|---|---|---|---|---|
| take_screenshot | 1,494 | 249 / 314 / 434 | 489 | 868k | 32% |
| evaluate_script | 2,962 | 203 / 2,058 / 29,358 | 0 | 742k | 27% |
| take_snapshot | 325 | 1,640 / 12,543 / 49,415 | 0 | 424k | 15% |
| navigate_page | 1,387 | 349 / 917 / 4,164 | 0 | 208k | 8% |

Definitions barely matter here: Claude Code's tool search defers them. Performance and memory tools were called
60–90 times each out of 8k — kept, because they are used, and disabling them saves only ~800 tokens of
definitions that load on demand anyway.

## 2. Where the weight comes from (`measure.py` on a real page)

- **Snapshots.** `take_snapshot` of the project's own GitHub page: **626,043 characters** (≈ 190k tokens). Claude
  Code saves anything over 50k characters to a file and the agent greps it — which is why the transcript max sits
  at ~49k. No flag limits it.
- **Screenshots.** The headless default viewport here was **1200×2029**. Claude fits the *long* side into 1568 px, so
  the image costs ≈ 1,940 tokens. `--screenshot-max-width 1024` changed nothing: 1024×1731 fits to the same
  927×1568. A sane viewport did: `--viewport 1280x800` → 1,365 tokens (−30%), `1024x768` → ~1,050 (−46%). WebP
  cut the payload from 674k to 91k base64 characters (PNG was large enough that Claude Code saved it to a file).
- **No server instructions**, 30 tools, ≈ 7k tokens of definitions.

## 3. RAM

- 33 server processes for 18 open Claude Code sessions: **two per session**, because the plugin and a project
  `.mcp.json` entry both started the same server. ≈ 85 MB footprint each, idle: ≈ 2.8 GB.
- 4 Chrome instances launched by those servers (Chrome starts on first use): ≈ 1.5 GB.
- Fix: one entry per session (drop the duplicate), close long-idle sessions. Flags don't move RAM much.

## 4. Agent check (`agent_run.py`, one run each — directional)

Task: open the repo page, take a screenshot, report stars and latest release. Both correct (55.0k, v1.12.0).

| | input tokens | turns | cost |
|---|---|---|---|
| current flags | 165,710 | 7 | $0.293 |
| `--viewport 1280x800 --screenshot-format webp` (+ two categories off) | 132,239 | 6 | $0.269 |

## Lessons for the skill

- **Check how the client resizes images before limiting one dimension.** Long-side fitting made the obvious flag
  useless; only the viewport moved the number.
- **Read real usage first.** The answer budget was screenshots, script results and snapshots — not the 30 tool
  definitions everyone complains about.
- **RAM is a config problem more than a server problem**: duplicate entries and one stdio process per session
  multiply quickly.
- **Some fixes are guidance, not code.** For snapshots: use `evaluate_script` to pull specific data, take a
  snapshot only to get element uids for clicking, and on heavy pages save it with `filePath` and search the file.
  With no server instructions, that guidance has to live in the user's CLAUDE.md or a skill — or in an upstream PR.
