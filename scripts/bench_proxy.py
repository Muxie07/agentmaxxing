"""Proxy overhead benchmark: tools/call latency direct vs through `agentmaxxing proxy`.

    uv run python scripts/bench_proxy.py [--calls 1000] [--warmup 50]

Starts a minimal stdio MCP server (this file with --serve) whose one tool, echo, returns its
input at once, so the difference between the two paths is the proxy. For each payload size
(about 200 bytes and about 10 KB of arguments) it runs warm-up calls and then timed calls,
sequentially, with the official `mcp` client: first straight to the server, then through the
proxy with a fresh key and a fresh receipt log. After each proxied run the log must hold
exactly warmup + calls receipts and verify cleanly. Writes results/bench/proxy_overhead.json.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import statistics
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def serve() -> None:
    from mcp.server.mcpserver import MCPServer

    server = MCPServer("bench-echo")

    @server.tool()
    def echo(text: str) -> str:
        """Return the input unchanged."""
        return text

    server.run("stdio")


def payload(target_bytes: int) -> dict[str, str]:
    """Arguments whose JSON encoding is target_bytes long."""
    overhead = len(json.dumps({"text": ""}))
    return {"text": "x" * max(1, target_bytes - overhead)}


async def measure(command: list[str], args: dict[str, str], warmup: int, calls: int) -> list[float]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=command[0], args=command[1:])
    times: list[float] = []
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        for i in range(warmup + calls):
            start = time.perf_counter()
            result = await session.call_tool("echo", args)
            elapsed = time.perf_counter() - start
            if result.is_error:
                raise RuntimeError(f"echo call {i} failed: {result}")
            if i >= warmup:
                times.append(elapsed * 1000)
    return times


def stats(ms: list[float]) -> dict[str, float]:
    cuts = statistics.quantiles(ms, n=100, method="inclusive")
    return {
        "median_ms": round(statistics.median(ms), 4),
        "p95_ms": round(cuts[94], 4),
        "p99_ms": round(cuts[98], 4),
        "mean_ms": round(statistics.fmean(ms), 4),
        "min_ms": round(min(ms), 4),
        "max_ms": round(max(ms), 4),
    }


def run(calls: int, warmup: int, sizes: list[int]) -> dict[str, Any]:
    from agentmaxxing.keys import generate, load_public
    from agentmaxxing.verify import verify_log

    server_cmd = [sys.executable, str(Path(__file__).resolve()), "--serve"]
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for size in sizes:
            args = payload(size)
            direct = asyncio.run(measure(server_cmd, args, warmup, calls))
            key, pub = generate(Path(tmp) / f"bench{size}")
            log = Path(tmp) / f"bench{size}.jsonl"
            proxy_cmd = [
                sys.executable, "-m", "agentmaxxing", "proxy",
                "--key", str(key), "--log", str(log), "--server-name", "bench-echo",
                "--", *server_cmd,
            ]  # fmt: skip
            proxied = asyncio.run(measure(proxy_cmd, args, warmup, calls))
            check = verify_log(log, load_public(pub))
            receipts = sum(1 for line in log.read_text("utf-8").splitlines() if line.strip())
            d, p = stats(direct), stats(proxied)
            rows.append(
                {
                    "payload_bytes": len(json.dumps(args)),
                    "calls_timed": calls,
                    "warmup_calls": warmup,
                    "direct": d,
                    "proxied": p,
                    "added_ms": {
                        k: round(p[k] - d[k], 4) for k in ("median_ms", "p95_ms", "p99_ms")
                    },
                    "proxied_log": {
                        "receipts": receipts,
                        "expected": warmup + calls,
                        "count_ok": receipts == warmup + calls,
                        "verifies": check.ok,
                        "verify_message": str(check),
                        "bytes": log.stat().st_size,
                    },
                }
            )
            print(
                f"{rows[-1]['payload_bytes']:>6} B  direct median {d['median_ms']:.3f} ms, "
                f"proxied {p['median_ms']:.3f} ms, added {p['median_ms'] - d['median_ms']:.3f} ms;"
                f" log {receipts} receipts, verifies={check.ok}",
                flush=True,
            )
    return {
        "date_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "machine": f"{platform.system()} {platform.release()} {platform.machine()}",
        "python": platform.python_version(),
        "method": (
            "sequential calls with the mcp ClientSession over stdio; latency = time from "
            "call_tool start to result; the proxy fsyncs one receipt per call (its normal mode)"
        ),
        "runs": rows,
    }


def main() -> int:
    if "--serve" in sys.argv:
        serve()
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calls", type=int, default=1000)
    parser.add_argument("--warmup", type=int, default=50)
    parser.add_argument("--sizes", default="200,10240", help="argument JSON sizes in bytes")
    parser.add_argument("--out", default=str(ROOT / "results/bench/proxy_overhead.json"))
    args = parser.parse_args()
    result = run(args.calls, args.warmup, [int(s) for s in args.sizes.split(",")])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", "utf-8", newline="\n")
    print(f"wrote {out}")
    ok = all(r["proxied_log"]["count_ok"] and r["proxied_log"]["verifies"] for r in result["runs"])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
