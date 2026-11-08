#!/usr/bin/env python3
"""Run one task through Claude Code with a single MCP server and report what the agent did.

    python3 agent_run.py --config servers.json --server lite --task "What's assigned to me?"
    python3 agent_run.py --config servers.json --server lite --task-file tasks.txt --runs 3 --json out.json
    python3 agent_run.py ... --no-tool-search     # every tool definition loaded up front, like clients without deferral

For each run: the tool calls in order (with errors and result sizes), turns, tokens, cost and the final
answer. Uses `claude -p --strict-mcp-config`, so only the named server is connected. Each run costs real
money (a few cents to tens of cents); --runs multiplies it.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from statistics import mean
from typing import Any


def expand(value: Any) -> Any:
    if isinstance(value, str):
        return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, list):
        return [expand(v) for v in value]
    if isinstance(value, dict):
        return {k: expand(v) for k, v in value.items()}
    return value


def run_once(spec: dict, server: str, task: str, tool_search: bool, model: str | None, timeout: float) -> dict:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump({"mcpServers": {server: spec}}, f)
        config_path = f.name
    os.chmod(config_path, 0o600)  # the file holds expanded secrets
    cmd = ["claude", "-p", task, "--mcp-config", config_path, "--strict-mcp-config",
           "--allowedTools", f"mcp__{server}__*", "ToolSearch",
           "--output-format", "stream-json", "--verbose"]
    if model:
        cmd += ["--model", model]
    env = {**os.environ, "ENABLE_TOOL_SEARCH": "true" if tool_search else "false"}
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    finally:
        os.unlink(config_path)

    calls: list[dict] = []
    by_id: dict[str, dict] = {}
    final: dict = {}
    for line in proc.stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "assistant":
            for block in event["message"].get("content", []):
                if block.get("type") == "tool_use":
                    call = {"tool": block["name"], "input": block.get("input", {})}
                    calls.append(call)
                    by_id[block["id"]] = call
        elif event.get("type") == "user":
            for block in event["message"].get("content", []):
                if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("tool_use_id") in by_id:
                    content = block.get("content")
                    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
                    by_id[block["tool_use_id"]].update(error=bool(block.get("is_error")), result_chars=len(text))
        elif event.get("type") == "result":
            final = event
    usage = final.get("usage") or {}
    server_calls = [c for c in calls if c["tool"].startswith(f"mcp__{server}__")]
    return {
        "ok": proc.returncode == 0 and bool(final),
        "answer": final.get("result", ""),
        "turns": final.get("num_turns"),
        "cost_usd": final.get("total_cost_usd"),
        "input_tokens": (usage.get("input_tokens") or 0) + (usage.get("cache_read_input_tokens") or 0)
        + (usage.get("cache_creation_input_tokens") or 0),
        "output_tokens": usage.get("output_tokens") or 0,
        "calls": calls,
        "server_calls": len(server_calls),
        "server_errors": sum(1 for c in server_calls if c.get("error")),
        "result_chars": sum(c.get("result_chars", 0) for c in server_calls),
        "stderr": proc.stderr[-500:] if proc.returncode else "",
    }


def short(value: Any, limit: int = 140) -> str:
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "…"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True, help="mcpServers JSON (same file as measure.py)")
    ap.add_argument("--server", required=True)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--task")
    group.add_argument("--task-file", help="one task per line")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--no-tool-search", action="store_true")
    ap.add_argument("--model")
    ap.add_argument("--timeout", type=float, default=600)
    ap.add_argument("--json", help="write full results here")
    args = ap.parse_args()

    spec = expand(json.load(open(args.config))["mcpServers"][args.server])
    tasks = [args.task] if args.task else [t.strip() for t in open(args.task_file) if t.strip()]
    report = []
    for task in tasks:
        runs = []
        for i in range(args.runs):
            print(f"\n=== {task!r} — run {i + 1}/{args.runs}", flush=True)
            r = run_once(spec, args.server, task, not args.no_tool_search, args.model, args.timeout)
            runs.append(r)
            for c in r["calls"]:
                flag = " ERROR" if c.get("error") else ""
                print(f"  {c['tool']}{flag} {short(c['input'])} -> {c.get('result_chars', '?')} chars")
            print(f"  turns {r['turns']} | tokens in {r['input_tokens']:,} out {r['output_tokens']:,} "
                  f"| ${r['cost_usd'] or 0:.3f} | {r['server_calls']} server calls, {r['server_errors']} errors")
            print(f"  answer: {r['answer'][:400]}")
            if not r["ok"]:
                print(f"  run failed: {r['stderr']}", file=sys.stderr)
        report.append({"task": task, "runs": runs})
        if args.runs > 1:
            ok = [r for r in runs if r["ok"]]
            if ok:
                print(f"  mean over {len(ok)} runs: ${mean(r['cost_usd'] or 0 for r in ok):.3f}, "
                      f"{mean(r['input_tokens'] for r in ok):,.0f} input tokens, "
                      f"{mean(r['server_calls'] for r in ok):.1f} calls, {sum(r['server_errors'] for r in ok)} errors")
    if args.json:
        with open(args.json, "w") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"\nwrote {args.json}")


if __name__ == "__main__":
    main()
