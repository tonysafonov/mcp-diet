# How clients load and limit tools

Facts that change what "lean" means. Claude Code facts are from https://code.claude.com/docs/en/mcp (checked
2026-11); other clients change often — re-check before quoting.

## Claude Code

**Tool search (default on recent models).** At session start only tool names and server instructions load;
a tool's definition loads when Claude searches for it. Consequences:
- Server instructions decide whether the server is considered at all. Lead with the words users type.
- Tool names are visible up front: make them specific (`search_issues`, not `search`).
- Definitions still cost tokens once loaded, and in full when tool search is off (`ENABLE_TOOL_SEARCH=false`,
  older models, some gateways) — measure both ways with `agent_run.py --no-tool-search`.

**Cut-offs.** Server instructions and descriptions of tools loaded up front: 4,096 characters. Descriptions
of tools loaded through tool search: 16,384. Search matches within the shorter limit, so search words go
first. `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` changes both.

**Load one tool up front.** `_meta: {"anthropic/alwaysLoad": true}` on the tool's `tools/list` entry.
Use for at most one or two tools almost every session needs.

**Result limits.** Warning above 10,000 tokens; default cap 25,000 tokens (`MAX_MCP_OUTPUT_TOKENS`).
Successful text results over 50,000 characters are saved to a file and replaced with a reference, unless the
tool sets `_meta["anthropic/maxResultSizeChars"]` (up to 500,000). Images stay under the token cap.

**Annotations it acts on.** `readOnlyHint`: runs in parallel with other read-only calls. `idempotentHint`:
may be repeated once on a new connection if an HTTP/claude.ai-connector call was pending when the connection
closed. `_meta["anthropic/requiresUserInteraction"]: true` forces a full approval prompt every call.

**What reaches the model.** Name, description and input schema become the tool definition (the API's
`input_schema`); output schemas and annotations don't. Count them separately (`measure.py` does).

## claude.ai (web, mobile) and Claude Desktop

- claude.ai custom connectors reach **remote** servers by URL, from Anthropic's cloud; a local stdio server
  can't be added there. Auth: OAuth, or static request headers (beta, limited organisations).
- Claude Desktop runs local servers from its JSON config or as a Desktop Extension (`.mcpb`, one-click
  install, secrets entered in a form).

## Other clients

Many still send every tool definition with every request (eager loading); some write definitions to disk and
expose one generic call tool. Yandex's own benchmark (habr.com/ru/companies/yandex/articles/1046191) found
eager loading of 87 tools cost ~39k tokens per request and up to 2× the resources of lazy loading on simple
tasks. Lean definitions matter most here.

## Where a server's own choices still dominate

Even with tool search, the answers a tool returns land in full (up to the limits above). A server that returns
pretty-printed raw API objects costs more per session than its definitions ever do.
