# Slimming patterns

Each pattern: what it is, the evidence it pays, how to apply it, where it backfires. Numbers come from the
Yandex Tracker case (`case-yandex-tracker.md`) unless noted.

## Tool surface

### Workflow tools + one escape hatch
**What.** A handful of tools for the jobs people actually do, plus one `call_api(method, path, body, params)`
that reaches the rest of the API.
**Evidence.** Official Tracker server: 71 tools, ~24.8k tokens of definitions. Lite: 8 workflow tools + 1
escape hatch, ~1.2k tokens, full API coverage. Anthropic's tool-writing guide: "more tools don't always lead to
better outcomes"; consolidate frequently chained operations.
**Apply.** Pick workflows from real usage (transcripts, logs, "what do people ask"). Merge read operations
that are almost always chained (issue + its comments + attachments + history → one `get_issue` with flags).
Merge "list options" and "do it" (`transition_issue` without `status` lists transitions). Keep the escape
hatch gentler about trimming (keep ids — follow-up calls need them).
**Backfires** when the long tail is the main use (an admin server), or when a client can't express the raw
call well. Keep a typed tool for anything used weekly.

### Resource-named tools and unambiguous parameters
**What.** `search_issues`, `get_issue(issue)`, `transition_issue(status)` instead of `search`, `get(key)`,
`transition(to)`.
**Evidence.** Generic names collide across servers in clients that don't prefix, and give tool search nothing
to match. Anthropic recommends `user_id` over `user`. Cost in Tracker lite: ~150 tokens for 9 tools.
**Apply.** Resource in the name; parameters named after what they hold. Service prefix (`tracker_…`) if the
server will sit next to similar ones in clients that don't namespace.

### Read-only mode by registration
**What.** A `READ_ONLY=1` mode that doesn't register write tools at all, rather than refusing calls.
**Evidence.** Halves the definitions (Tracker lite: ~1.2k → ~0.6k tokens) and the model can't even try.

## Definitions

### Help text in errors, not in schemas
**What.** Move manuals (query languages, format rules) out of descriptions into the error returned when the
input is wrong.
**Evidence.** The official Tracker `search_issues` description alone is 7.7k characters of query-language
rules, paid every session. Lite returns a 600-character cheat sheet only when Tracker rejects a query.
**Apply.** Attach the help only to errors it explains (a bad page size is not a query error — don't confuse
the model with irrelevant help).
**Backfires** if the model fails the first attempt most of the time: then the manual costs a round trip each
time. Measure error rate with `agent_run.py`; keep the two or three rules that prevent most failures in the
description.

### Server instructions written for search
**What.** Instructions that lead with product names, domain words, other languages users write in, and the
identifiers that signal the service (keys like `DEV-123`, URLs).
**Evidence.** With Claude Code's tool search only names + instructions load up front. The official Tracker
server ships none; aikts ships 4,961 characters, past the 4,096 cut. A Russian request ("что у меня в
трекере") found Tracker lite through tool search because its instructions start with
"Yandex Tracker (Яндекс Трекер…)".
**Apply.** Under ~600 characters. Category, triggers, key capabilities, one non-obvious tip.

### Descriptions: purpose, when, returns
**What.** One or two sentences: what it does, when to use it (and when a sibling tool is better), what comes
back. Examples only where a format is non-obvious.
**Apply.** Search words first: tool search matches within the shorter cut-off. Delete restated parameter docs.

## Answers

### Collapse references to display text
**What.** `{"self": "...", "id": "8000…", "display": "Anna Petrova", "cloudUid": "…"}` → `"Anna Petrova"`;
an issue reference → `"DEV-0 Auth epic"` (key + title).
**Evidence.** Anthropic: resolving opaque ids to names improves retrieval precision. Tracker answers 1.4–30×
smaller than competitors' for the same questions.
**Backfires** when the next call needs the id. Keep ids where they're the handle for follow-ups (comment ids,
board ids) — or in the escape hatch's output.

### Drop bookkeeping and empties; compact JSON; trim timestamps
**What.** Remove `self`, `version`, internal uids, counters, `null`/`""`/`[]`; `separators=(",", ":")`;
`2026-11-08T17:20:30.504+0000` → `2026-11-08T17:20Z`.
**Evidence.** aikts returns pretty-printed full objects: one search of 12 issues was 37.8k characters; lite
returned 1.2k for the same question.

### Lists as lines
**What.** Search results as one line per item (`key | status | assignee | updated | title`) with a header
("12 of 40, page 1") and a next-step line ("More: page=2, or narrow the query").
**Apply.** Columns the user would scan; full details through the get-tool.

### Cap single fields, clamp inputs
**What.** Cut a description/comment over N characters with a pointer to the full text; clamp `limit` to a
sane range and `page` to ≥ 1; reject or ignore negative counts.
**Evidence.** Claude Code warns above 10k tokens, caps at 25k, saves text over 50k characters to a file.
`comments=-1` in Python silently returned all-but-first via `[-(-1):]`.

### Images: size by the long side
**What.** Claude fits an image's long side into 1568 px and charges ≈ width × height / 750. Limit the dimension that
ends up longest, usually through the viewport or window size, not the width.
**Evidence.** chrome-devtools-mcp's headless viewport was 1200×2029: `--screenshot-max-width 1024` saved nothing,
`--viewport 1280x800` saved 30% per screenshot (`case-chrome-devtools.md`). WebP/JPEG shrink the payload, not the tokens.

### Local files for binary content
**What.** Download images from attachments to a temp path and return the path; the agent opens it with its
own file reader.
**Evidence.** No base64 in the context; screenshots are one of the most-used attachment reads in practice.

## Errors

### Errors that say what to do next
**What.** 401 → "token invalid or expired, get a new one at …"; 403 → "check org id and scopes"; 404 → "not
found or not visible; search_issues finds keys". Ambiguous name → the candidates, not a guess.
**Apply.** In Python v2 raise `ToolError` with the message: an unexpected exception reaches the model only as
`Error executing tool <name>`.

## Annotations
`readOnlyHint` lets Claude Code run reads in parallel; `idempotentHint` lets it retry a call to a remote server
once after a dropped connection; `destructiveHint=False` on additive tools stops clients treating them as
dangerous. They cost ~30 characters per tool. Set them honestly.
