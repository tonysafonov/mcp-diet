# SDK notes

## Python, `mcp` 2.x (`MCPServer`)

- Import: `from mcp.server import MCPServer`; `mcp.server.fastmcp` is gone (v1 only). Docs index:
  https://py.sdk.modelcontextprotocol.io/llms.txt
- **Structured copies.** A tool annotated `-> str` gets an `output_schema` and returns its text twice
  (`content` and `structured_content: {"result": ...}`). For text-for-the-model tools pass
  `structured_output=False` to `@mcp.tool()`. Return a Pydantic model only when the output is always the same
  JSON shape.
- **Result serialization.** Non-string returns are serialized with `indent=2`. Return a compact string
  (`json.dumps(x, ensure_ascii=False, separators=(",", ":"))`) when size matters.
- **Schema noise (2.3.0).** pydantic adds a `title` to every property and the arguments model, and each
  `X | None` parameter becomes `anyOf: [X, {"type": "null"}]`. Newer SDK docs say titles are dropped; check the
  version you ship. To strip them today you can post-process `mcp._tool_manager._tools[name].parameters` after
  registration — a **private** attribute: guard it so the server still works (just heavier) if it moves.
- **Errors.** `ToolError` → `is_error=True` with `Error executing tool <name>: <message>`. Any other exception
  → the model sees only `Error executing tool <name>`. Re-raise upstream failures as `ToolError`.
- **Sync tools** run on a worker thread (`anyio.to_thread`), so read-only calls can overlap. Share an
  `httpx.Client` (thread-safe) or create an `AsyncClient` in the lifespan for `async def` tools.
- **Server instructions:** `MCPServer("name", instructions="...")`. **Tool `_meta`:** `@mcp.tool(meta={...})`.
- **Annotations:** `ToolAnnotations(read_only_hint=True, ...)` (camelCase on the wire).
- `mcp` 2.x depends on `httpx2`, not `httpx`; declare `httpx` yourself if you use it.
- Memory: importing the 2.3 server stack is ~60 MB RSS and ~0.3 s; a stdlib-only JSON-RPC loop is ~15–20 MB
  if footprint matters (rarely does next to the client itself).

## Python, `mcp` 1.x (`FastMCP`)

- Same knobs: `FastMCP("name", instructions=...)`, `@mcp.tool(meta=..., structured_output=False)`.
- `ToolAnnotations(readOnlyHint=True)`.

## TypeScript, `@modelcontextprotocol/server` 2.x

- Instructions: `new McpServer({ name, version }, { instructions: "..." })`.
- Tool `_meta` and `annotations` go in the `registerTool` config.
- Declare `outputSchema` only on always-JSON tools; with it, every successful result must carry matching
  `structuredContent`. Text tools: return text only.
- Zod `.describe()` text is the parameter documentation; keep it short.

## Any language

- stdio: never write to stdout except protocol messages; log to stderr.
- Lazy credential checks (fail on first call, not at startup) let registries and clients list tools without
  secrets — useful for catalogs that introspect servers.
