# Case: Yandex Tracker — 71 tools to 9

Server: [yandex-tracker-mcp-lite](https://github.com/tonysafonov/yandex-tracker-mcp-lite). Compared with the
official server (`mcp.tracker.yandex.net`) and [aikts/yandex-tracker-mcp](https://github.com/aikts/yandex-tracker-mcp)
(commit `51a0c0d`) on one organisation, 2026-11-08, with `scripts/measure.py`. Tokens estimated at chars / 3.3.

## Definitions

| | tools | tools/list chars | seen by the model | ≈ tokens | instructions |
|---|---|---|---|---|---|
| official | 71 | 84,684 | 81,761 | 24,776 | none |
| aikts | 55 | 200,864 | 68,226 | 20,675 | 4,961 chars (past the 4,096 cut) |
| aikts + entities | 94 | 468,529 | 144,825 | 43,886 | |
| lite | 9 | 4,355 | 4,044 | 1,225 | 355 chars |

aikts: 128k of its 201k tools/list characters are output schemas (not sent to the model); 269 pydantic `title`
keys and 98 nullable unions in input schemas. Official: one description (`search_issues`) is 7.7k characters
of query-language manual.

## Answers (characters)

| question | official | aikts | lite |
|---|---|---|---|
| who am I | 107 | 206 | 74 |
| read an issue | 707 | 2,561 | 511 |
| issue + last 5 comments | 1,454 | 4,000 (2 calls) | 691 |
| search a queue (12 issues) | 3,537 | 27,785 | 918 |
| available transitions | 1,022 | 210 | 31 |

## What made the difference

1. 8 workflow tools + `call_api` escape hatch (patterns: workflow tools, escape hatch).
2. `get_issue` returns comments, attachments (images downloaded to local paths) and history in one call.
3. Query-language help returned only with query errors.
4. References collapsed to display text, bookkeeping dropped, compact JSON, minute timestamps; search as lines.
5. Instructions led with "Yandex Tracker (Яндекс Трекер, tracker.yandex.ru): issues, tickets, задачи, тикеты".
6. pydantic titles and nullable unions stripped; `structured_output=False`.
7. Edge cases found later with mcp-builder's checklist: `limit` clamp, `comments=-1`, 8k-character field cap.

## Agent check

`claude -p` with only the lite server, a Russian request ("Что у меня сейчас открыто в трекере? Какая из
открытых задач самая старая, и есть ли в ней комментарии?"): tool search found the server, 3 tool calls, no
errors, correct answer, $0.24.

## Trade-offs left open

- Answer format (compact JSON vs Markdown) chosen by taste, not measured.
- No service prefix on `whoami` / `call_api` (collision risk in clients that don't namespace).
- No eval set yet beyond a handful of agent runs.
