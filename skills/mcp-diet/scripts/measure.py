#!/usr/bin/env python3
"""Measure what MCP servers put into a model's context. Standard library only.

Reads servers from an `mcpServers` config (the format of .mcp.json / claude_desktop_config.json):

    {"mcpServers": {
        "lite":     {"command": "uvx", "args": ["my-server"], "env": {"API_KEY": "..."}},
        "official": {"type": "http", "url": "https://example.com/mcp", "headers": {"Authorization": "Bearer ..."}}
    }}

and reports, per server:
  - tools/list as sent, and the part a client turns into the model's tool definitions
    (name + description + inputSchema; outputSchema, annotations and titles stay in the client)
  - the heaviest tools, and where their weight comes from
  - server instructions (with tool search, Claude Code loads only names + instructions up front)
  - optionally, the size of answers to the same questions (--cases)

Tokens are estimated at --chars-per-token (3.3 fits Claude on mixed JSON and prose). With
ANTHROPIC_API_KEY set, tool definitions are also counted exactly via /v1/messages/count_tokens.

    python3 measure.py --config servers.json
    python3 measure.py --config servers.json --cases cases.json --json out.json

cases.json maps a question to the calls each server needs to answer it (calls are summed):

    {"read one issue": {"lite": [["get_issue", {"issue": "DEV-1"}]],
                        "official": [["get_issue", {"issue": "DEV-1"}]]}}

Values like ${VAR} in the config are taken from the environment, so secrets stay out of the file.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import struct
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from typing import Any

PROTOCOL = "2025-06-18"
MODEL_FIELDS = ("name", "description", "inputSchema")


def expand(value: Any) -> Any:
    """Replace ${VAR} with environment values, recursively."""
    if isinstance(value, str):
        return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, list):
        return [expand(v) for v in value]
    if isinstance(value, dict):
        return {k: expand(v) for k, v in value.items()}
    return value


class StdioServer:
    def __init__(self, spec: dict, timeout: float):
        env = {**os.environ, **{k: str(v) for k, v in (spec.get("env") or {}).items()}}
        self.proc = subprocess.Popen(
            [spec["command"], *spec.get("args", [])], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, env=env, cwd=spec.get("cwd"),
        )
        self.timeout = timeout
        self.next_id = 0

    def _send(self, message: dict) -> None:
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def request(self, method: str, params: dict) -> dict:
        self.next_id += 1
        my_id = self.next_id
        self._send({"jsonrpc": "2.0", "id": my_id, "method": method, "params": params})
        result: dict = {}

        def read() -> None:
            for line in self.proc.stdout:
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    continue  # a server printing to stdout; ignore and keep reading
                if message.get("id") == my_id:
                    result.update(message)
                    return

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        reader.join(self.timeout)
        if not result:
            raise RuntimeError(f"{method}: no answer within {self.timeout:.0f}s (is the command right?)")
        return result

    def notify(self, method: str) -> None:
        self._send({"jsonrpc": "2.0", "method": method})

    def close(self) -> None:
        self.proc.kill()


class HttpServer:
    def __init__(self, spec: dict, timeout: float):
        self.url = spec["url"]
        self.headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                        **(spec.get("headers") or {})}
        self.timeout = timeout
        self.next_id = 0

    def _post(self, message: dict) -> dict | None:
        body = json.dumps(message).encode()
        req = urllib.request.Request(self.url, data=body, headers=self.headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                if sid := resp.headers.get("Mcp-Session-Id"):
                    self.headers["Mcp-Session-Id"] = sid
                text = resp.read().decode()
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"HTTP {e.code}: {e.read().decode()[:300]}") from None
        if not text.strip():
            return None
        if "data:" in text[:200] or text.startswith("event:"):
            data = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]
            for chunk in data:
                parsed = json.loads(chunk)
                if parsed.get("id") == message.get("id"):
                    return parsed
            return json.loads(data[-1]) if data else None
        return json.loads(text)

    def request(self, method: str, params: dict) -> dict:
        self.next_id += 1
        return self._post({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params}) or {}

    def notify(self, method: str) -> None:
        try:
            self._post({"jsonrpc": "2.0", "method": method})
        except RuntimeError:
            pass  # some servers answer notifications with 202 + empty body or reject them; not fatal

    def close(self) -> None:
        pass


def connect(spec: dict, timeout: float):
    server = HttpServer(spec, timeout) if spec.get("url") else StdioServer(spec, timeout)
    init = server.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                         "clientInfo": {"name": "mcp-diet", "version": "0.1"}})
    if "error" in init:
        raise RuntimeError(f"initialize failed: {init['error']}")
    server.notify("notifications/initialized")
    return server, init.get("result", {})


def list_tools(server) -> list[dict]:
    tools, cursor = [], None
    while True:
        answer = server.request("tools/list", {"cursor": cursor} if cursor else {})
        if "error" in answer:
            raise RuntimeError(f"tools/list failed: {answer['error']}")
        result = answer.get("result", {})
        tools += result.get("tools", [])
        cursor = result.get("nextCursor")
        if not cursor:
            return tools


def size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False))


def model_part(tool: dict) -> dict:
    return {k: tool.get(k) for k in MODEL_FIELDS}


def breakdown(tool: dict) -> dict[str, int]:
    """Where a tool's model-visible weight comes from."""
    schema = tool.get("inputSchema") or {}
    blob = json.dumps(schema)
    return {
        "description": len(tool.get("description") or ""),
        "schema": len(blob),
        "titles": len(re.findall(r'"title":', blob)),
        "nullable_unions": blob.count('{"type": "null"}'),
        "params": len((schema.get("properties") or {})),
    }


CUT = 4096  # Claude Code cuts server instructions and up-front tool descriptions here


def warnings(info: dict, tools: list[dict]) -> list[str]:
    """Things a slimming pass should look at first."""
    out = []
    if not info["instructions"]:
        out.append("no server instructions: with tool search the model sees only tool names")
    elif len(info["instructions"]) > CUT:
        out.append(f"instructions are {len(info['instructions']):,} chars; Claude Code cuts them at {CUT:,}")
    long_desc = [t["name"] for t in tools if len(t.get("description") or "") > CUT]
    if long_desc:
        out.append(f"descriptions over {CUT:,} chars (cut when loaded up front): {', '.join(long_desc[:5])}")
    blob = json.dumps([t.get("inputSchema") for t in tools])
    if (n := len(re.findall(r'"title":', blob))) > len(tools):
        out.append(f"{n} auto-generated 'title' keys in input schemas (pydantic noise the model doesn't need)")
    if (n := blob.count('{"type": "null"}')) > 3:
        out.append(f"{n} nullable unions (anyOf [X, null]) in input schemas")
    if info["output_schema_chars"] > info["model_chars"]:
        out.append("output schemas outweigh everything the model sees: check that text tools don't also return structured copies")
    reads = sum(1 for t in tools if (t.get("annotations") or {}).get("readOnlyHint"))
    if tools and reads == 0:
        out.append("no tool is marked readOnlyHint: clients can't run reads in parallel or auto-approve them")
    return out


def count_tokens_exact(tools: list[dict], model: str) -> int | None:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key or not tools:
        return None
    defs = [{"name": t["name"], "description": t.get("description", ""),
             "input_schema": t.get("inputSchema") or {"type": "object"}} for t in tools]

    def call(with_tools: bool) -> int:
        body = {"model": model, "messages": [{"role": "user", "content": "Hello"}]}
        if with_tools:
            body["tools"] = defs
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages/count_tokens", data=json.dumps(body).encode(), method="POST",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)["input_tokens"]

    try:
        return call(True) - call(False)
    except Exception as e:  # noqa: BLE001 - report and fall back to the estimate
        print(f"  (exact count failed: {e})", file=sys.stderr)
        return None


def image_dims(data: bytes) -> tuple[int, int] | None:
    """Width and height of a PNG, JPEG or WebP from its header."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i < len(data) - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            if data[i + 1] in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind = data[12:16]
        if kind == b"VP8X":
            return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
        if kind == b"VP8 ":
            w, h = struct.unpack("<HH", data[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if kind == b"VP8L":
            bits = int.from_bytes(data[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return None


def image_tokens(b64: str) -> int:
    """Claude's estimate for an image: width * height / 750 after fitting the long side into 1568 px."""
    try:
        dims = image_dims(base64.b64decode(b64[:65536] + "=" * (-len(b64[:65536]) % 4)))
    except Exception:  # noqa: BLE001
        dims = None
    if not dims:
        return 0
    w, h = dims
    scale = min(1.0, 1568 / max(w, h))
    return int(w * scale * h * scale / 750)


def call_result(server, name: str, args: dict) -> tuple[str, int]:
    """Text of a tool result and the estimated tokens of any images in it."""
    answer = server.request("tools/call", {"name": name, "arguments": args})
    if "error" in answer:
        return f"PROTOCOL ERROR {answer['error']}", 0
    content = answer.get("result", {}).get("content", [])
    text = "".join(c.get("text", "") for c in content if c.get("type") == "text")
    return text, sum(image_tokens(c.get("data", "")) for c in content if c.get("type") == "image")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True, help="mcpServers JSON (e.g. .mcp.json)")
    ap.add_argument("--server", action="append", help="measure only these servers (repeatable)")
    ap.add_argument("--cases", help="JSON: question -> {server: [[tool, args], ...]}")
    ap.add_argument("--top", type=int, default=5, help="heaviest tools to list per server")
    ap.add_argument("--chars-per-token", type=float, default=3.3)
    ap.add_argument("--model", default="claude-sonnet-5-5", help="model for exact counts (needs ANTHROPIC_API_KEY)")
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--json", help="write full results here")
    args = ap.parse_args()

    servers_cfg = expand(json.load(open(args.config)).get("mcpServers", {}))
    names = args.server or list(servers_cfg)
    cases = json.load(open(args.cases)) if args.cases else {}
    est = lambda chars: round(chars / args.chars_per_token)  # noqa: E731
    results: dict[str, Any] = {"servers": {}, "answers": []}
    live: dict[str, Any] = {}

    for name in names:
        try:
            server, init = connect(servers_cfg[name], args.timeout)
            tools = list_tools(server)
        except Exception as e:  # noqa: BLE001
            print(f"\n## {name}: failed: {e}")
            results["servers"][name] = {"error": str(e)}
            continue
        live[name] = server
        seen = sum(size(model_part(t)) for t in tools)
        full = sum(size(t) for t in tools)
        instructions = init.get("instructions") or ""
        heavy = sorted(tools, key=lambda t: -size(model_part(t)))[: args.top]
        info = {
            "tools": len(tools), "tools_list_chars": full, "model_chars": seen, "model_tokens_est": est(seen),
            "model_tokens_exact": count_tokens_exact(tools, args.model),
            "output_schema_chars": sum(size(t.get("outputSchema")) for t in tools if t.get("outputSchema")),
            "instructions_chars": len(instructions), "instructions": instructions,
            "read_only_annotated": sum(1 for t in tools if (t.get("annotations") or {}).get("readOnlyHint")),
            "heaviest": [{"name": t["name"], "chars": size(model_part(t)), **breakdown(t)} for t in heavy],
        }
        results["servers"][name] = info

        print(f"\n## {name}")
        exact = f", exact {info['model_tokens_exact']:,}" if info["model_tokens_exact"] is not None else ""
        print(f"{len(tools)} tools | tools/list {full:,} chars | seen by the model {seen:,} chars "
              f"≈ {est(seen):,} tokens{exact}")
        if info["output_schema_chars"]:
            print(f"output schemas: {info['output_schema_chars']:,} chars (in tools/list, not sent to the model)")
        print(f"instructions: {len(instructions)} chars"
              + (f" — {instructions[:120]!r}" if instructions else " — none (tool search has only tool names to go on)"))
        print(f"readOnlyHint on {info['read_only_annotated']} of {len(tools)} tools")
        for warning in warnings(info, tools):
            print(f"  ! {warning}")
        print("heaviest tools (chars | description | schema | titles | nullable unions | params):")
        for h in info["heaviest"]:
            print(f"  {h['chars']:>6,}  {h['name']:<32} {h['description']:>6,} {h['schema']:>7,} "
                  f"{h['titles']:>4} {h['nullable_unions']:>4} {h['params']:>4}")

    if cases:
        print("\n## answers (characters returned; + estimated image tokens)")
        cols = [n for n in names if n in live]
        print("| question | " + " | ".join(cols) + " |")
        print("|---" * (len(cols) + 1) + "|")
        for question, per_server in cases.items():
            row: dict[str, Any] = {"case": question}
            for name in cols:
                calls = per_server.get(name)
                if not calls:
                    row[name] = None
                    continue
                parts = [call_result(live[name], tool, a) for tool, a in calls]
                row[name] = sum(len(t) for t, _ in parts)
                row[f"{name}_image_tokens"] = sum(i for _, i in parts)
                row[f"{name}_tokens_est"] = est(row[name]) + row[f"{name}_image_tokens"]
                row[f"{name}_sample"] = " / ".join(t[:300] for t, _ in parts)
            results["answers"].append(row)

            def cell(n: str) -> str:
                if row[n] is None:
                    return "-"
                img = row[f"{n}_image_tokens"]
                return f"{row[n]:,}" + (f" (+{img:,} img tok)" if img else "")

            print(f"| {question} | " + " | ".join(cell(n) for n in cols) + " |")

    for server in live.values():
        server.close()
    if args.json:
        with open(args.json, "w") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        print(f"\nwrote {args.json}")


if __name__ == "__main__":
    main()
