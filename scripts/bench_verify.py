"""Verification throughput: time `agentmaxxing verify` on logs of 10^3 to 10^6 receipts.

    uv run python scripts/bench_verify.py [--sizes 1000,10000,100000,1000000] [--repeats 3]

Logs are built with the real receipt code (receipts.make_receipt: canonical JSON, SHA-256 hash
chain, Ed25519 signature), with realistic arguments and results so each line is about 500 bytes.
Lines are written in one buffered pass instead of ReceiptLog.append, which fsyncs every receipt;
the bytes on disk are the same. Each size is verified with the CLI as a subprocess, so the time
includes interpreter start-up, as a user would see it. If building or verifying a size takes
more than --limit seconds (default 600), larger sizes are skipped and the reason is recorded.
Writes results/bench/verify_throughput.json.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentmaxxing.keys import generate, load_private
from agentmaxxing.receipts import GENESIS_HASH, make_receipt

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ("read_file", "http_get", "db_query", "send_email", "search", "calculator")


def build(path: Path, key_prefix: Path, n: int) -> tuple[float, int]:
    """Write n chained, signed receipts. Returns (seconds, bytes)."""
    key = load_private(key_prefix.with_suffix(".key"))
    prev = GENESIS_HASH
    start = time.perf_counter()
    with path.open("w", encoding="utf-8", newline="\n", buffering=1 << 20) as fh:
        for i in range(n):
            tool = TOOLS[i % len(TOOLS)]
            receipt = make_receipt(
                private_key=key,
                server="bench",
                tool=tool,
                args={"path": f"reports/q{i % 4 + 1}/summary-{i}.txt"},
                result={"status": 200, "body": f"row {i}: total 9,450 dollars, ok"},
                status="ok" if i % 10 else "error",
                duration_ms=i % 900,
                prev_hash=prev,
            )
            prev = receipt.data["hash"]
            fh.write(receipt.to_line() + "\n")
    return time.perf_counter() - start, path.stat().st_size


def verify_once(log: Path, pub: Path, limit: float) -> tuple[float, str]:
    start = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-m", "agentmaxxing", "verify", str(log), "--pubkey", str(pub)],
        capture_output=True,
        text=True,
        timeout=limit,
        check=False,
    )
    elapsed = time.perf_counter() - start
    if proc.returncode != 0:
        raise RuntimeError(f"verify failed: {proc.stdout} {proc.stderr}")
    return elapsed, proc.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", default="1000,10000,100000,1000000")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--limit", type=float, default=600.0)
    parser.add_argument("--out", default=str(ROOT / "results/bench/verify_throughput.json"))
    args = parser.parse_args()
    rows: list[dict[str, Any]] = []
    stopped: str | None = None
    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp) / "bench"
        _, pub = generate(prefix)
        for n in (int(s) for s in args.sizes.split(",")):
            if stopped:
                break
            log = Path(tmp) / f"log_{n}.jsonl"
            build_s, size = build(log, prefix, n)
            if build_s > args.limit:
                stopped = f"building {n} receipts took {build_s:.0f} s (> {args.limit:.0f} s)"
            times: list[float] = []
            message = ""
            try:
                for _ in range(args.repeats):
                    t, message = verify_once(log, pub, args.limit)
                    times.append(t)
            except subprocess.TimeoutExpired:
                stopped = f"verifying {n} receipts took more than {args.limit:.0f} s"
            except RuntimeError as exc:  # e.g. out of memory on a very large log
                stopped = f"verifying {n} receipts failed: {str(exc)[:300]}"
            if times:
                med = statistics.median(times)
                rows.append(
                    {
                        "receipts": n,
                        "file_bytes": size,
                        "bytes_per_receipt": round(size / n, 1),
                        "build_seconds": round(build_s, 2),
                        "verify_seconds_runs": [round(t, 3) for t in times],
                        "verify_seconds_median": round(med, 3),
                        "receipts_per_second": round(n / med),
                        "cli_output": message,
                    }
                )
                print(
                    f"{n:>9} receipts  {size / 1e6:8.1f} MB  build {build_s:7.1f} s  "
                    f"verify median {med:7.2f} s  {n / med:>10,.0f} receipts/s",
                    flush=True,
                )
            log.unlink()
            if build_s > args.limit or (times and max(times) > args.limit):
                stopped = stopped or f"size {n} exceeded {args.limit:.0f} s"
    result = {
        "date_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "machine": f"{platform.system()} {platform.release()} {platform.machine()}",
        "python": platform.python_version(),
        "method": (
            "`python -m agentmaxxing verify LOG --pubkey PUB` as a subprocess, wall-clock, "
            f"{args.repeats} runs per size; includes interpreter start-up"
        ),
        "stopped_early": stopped,
        "rows": rows,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", "utf-8", newline="\n")
    if stopped:
        print(f"stopped early: {stopped}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
