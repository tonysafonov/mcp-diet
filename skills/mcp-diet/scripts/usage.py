#!/usr/bin/env python3
"""What an MCP server actually cost you: tool calls and answer sizes from Claude Code transcripts.

    python3 usage.py chrome-headless plugin_chrome-devtools-mcp_chrome-devtools
    python3 usage.py tracker --root ~/.claude/projects --json usage.json

Arguments are server names as they appear in tool names (`mcp__<server>__<tool>`). Reads every
transcript under --root (Claude Code keeps them for a limited time, so this covers recent weeks), pairs each
tool call with its result, and reports per tool: calls, text size (median, p90, max), images and their
estimated tokens, and the estimated total. Text results over ~50,000 characters were saved to a file by
Claude Code, so the transcript holds only a reference: the max column tops out there.

Use it to pick which tools to keep (real usage, not guesses) and which answers to slim first.
"""

from __future__ import annotations

import argparse
import base64
import collections
import glob
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(__file__))
from measure import image_dims  # noqa: E402


def image_tokens(data: str) -> int:
    try:
        dims = image_dims(base64.b64decode(data[:65536] + "=" * (-len(data[:65536]) % 4)))
    except Exception:  # noqa: BLE001
        return 0
    if not dims:
        return 0
    w, h = dims
    scale = min(1.0, 1568 / max(w, h))
    return int(w * scale * h * scale / 750)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("servers", nargs="+", help="server names as in mcp__<server>__<tool>")
    ap.add_argument("--root", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--chars-per-token", type=float, default=3.3)
    ap.add_argument("--json")
    args = ap.parse_args()

    prefixes = tuple(f"mcp__{s}__" for s in args.servers)
    pending: dict[str, str] = {}
    stats = collections.defaultdict(lambda: {"calls": 0, "text": [], "images": 0, "image_tokens": 0})
    files = glob.glob(os.path.join(args.root, "**", "*.jsonl"), recursive=True)
    for path in files:
        with open(path, errors="ignore") as f:
            for line in f:
                if '"tool_use"' not in line and '"tool_result"' not in line:
                    continue
                try:
                    content = (json.loads(line).get("message") or {}).get("content")
                except json.JSONDecodeError:
                    continue
                if not isinstance(content, list):
                    continue
                for block in content:
                    if block.get("type") == "tool_use" and block.get("name", "").startswith(prefixes):
                        pending[block["id"]] = block["name"].split("__", 2)[-1]
                    elif block.get("type") == "tool_result" and block.get("tool_use_id") in pending:
                        s = stats[pending.pop(block["tool_use_id"])]
                        s["calls"] += 1
                        parts = block.get("content")
                        parts = [{"type": "text", "text": parts}] if isinstance(parts, str) else (parts or [])
                        s["text"].append(sum(len(p.get("text", "")) for p in parts if p.get("type") == "text"))
                        for p in parts:
                            if p.get("type") == "image":
                                s["images"] += 1
                                s["image_tokens"] += image_tokens((p.get("source") or {}).get("data", ""))

    if not stats:
        print(f"No calls to {', '.join(args.servers)} in {len(files)} transcripts under {args.root}")
        return
    rows = []
    for tool, s in stats.items():
        text = s["text"] or [0]
        p90 = statistics.quantiles(text, n=10)[8] if len(text) >= 10 else max(text)
        total = sum(text) / args.chars_per_token + s["image_tokens"]
        rows.append({"tool": tool, "calls": s["calls"], "text_median": int(statistics.median(text)), "text_p90": int(p90),
                     "text_max": max(text), "images": s["images"], "image_tokens": s["image_tokens"], "tokens_est": int(total)})
    rows.sort(key=lambda r: -r["tokens_est"])
    grand = sum(r["tokens_est"] for r in rows)
    print(f"{'tool':30} {'calls':>6} {'text p50':>9} {'p90':>8} {'max':>8} {'images':>7} {'img tok':>9} {'≈tokens':>10} {'share':>6}")
    for r in rows:
        print(f"{r['tool']:30} {r['calls']:>6} {r['text_median']:>9,} {r['text_p90']:>8,} {r['text_max']:>8,} "
              f"{r['images']:>7} {r['image_tokens']:>9,} {r['tokens_est']:>10,} {r['tokens_est'] / grand:>6.0%}")
    print(f"total ≈ {grand:,} tokens over {sum(r['calls'] for r in rows):,} calls ({len(files)} transcripts)")
    if args.json:
        with open(args.json, "w") as f:
            json.dump(rows, f, indent=2)


if __name__ == "__main__":
    main()
