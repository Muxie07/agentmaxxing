"""Tamper-detection suite: attack valid receipt logs and check that `verify_log` catches it.

    uv run python scripts/bench_tamper.py [--logs 1000] [--receipts 100] [--seed 0]

Builds --logs valid logs of --receipts receipts each with the real receipt code, then makes one
attacked copy per log for each attack below and verifies it with the real verifier. Per attack
it reports the detection rate and how often the reported line number is the expected one.

Attacks (line i chosen uniformly at random per log, seed --seed):
  edit_field        change tool, server, args, result, status or duration_ms on line i
  delete_line       remove line i (i = last line is a tail cut; see cut_tail)
  insert_forged     insert a receipt signed with another key, correctly chained, at position i
  swap_lines        exchange lines i < j
  truncate_last     cut the last line part-way (no final newline)
  cut_tail          remove the last k whole receipts (k = 1..10), verified without expect_head
  cut_tail_head     the same cut, verified with expect_head = the original head hash
  wrong_key         verify an untouched log with an unrelated public key
Writes results/bench/tamper_suite.json.
"""

from __future__ import annotations

import argparse
import json
import platform
import random
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from agentmaxxing.receipts import GENESIS_HASH, canonical_json, compute_hash, make_receipt
from agentmaxxing.verify import verify_log

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ("read_file", "http_get", "db_query", "send_email", "search", "calculator")
Lines = list[str]


def build(key: Ed25519PrivateKey, n: int, tag: int) -> Lines:
    prev, lines = GENESIS_HASH, []
    for i in range(n):
        r = make_receipt(
            private_key=key,
            server="bench",
            tool=TOOLS[i % len(TOOLS)],
            args={"path": f"logs/{tag}/item-{i}.txt"},
            result={"status": 200, "body": f"log {tag} row {i}: total 9,450"},
            status="ok" if i % 10 else "error",
            duration_ms=i % 900,
            prev_hash=prev,
        )
        prev = r.data["hash"]
        lines.append(r.to_line())
    return lines


def edit_field(lines: Lines, rng: random.Random, _k: Ed25519PrivateKey) -> tuple[Lines, int]:
    i = rng.randrange(len(lines))
    rec = json.loads(lines[i])
    field = rng.choice(["tool", "server", "args", "result", "status", "duration_ms"])
    if field == "status":
        rec["status"] = "error" if rec["status"] == "ok" else "ok"
    elif field == "duration_ms":
        rec["duration_ms"] += 1
    elif field in ("args", "result"):
        rec[field] = {**rec[field], "edited": True}
    else:
        rec[field] = rec[field] + "x"
    out = list(lines)
    out[i] = canonical_json(rec)
    return out, i + 1


def delete_line(lines: Lines, rng: random.Random, _k: Ed25519PrivateKey) -> tuple[Lines, int]:
    i = rng.randrange(len(lines))
    return lines[:i] + lines[i + 1 :], i + 1


def insert_forged(
    lines: Lines, rng: random.Random, attacker: Ed25519PrivateKey
) -> tuple[Lines, int]:
    i = rng.randrange(len(lines) + 1)  # position 0..n; the forged line becomes line i+1
    prev = GENESIS_HASH if i == 0 else json.loads(lines[i - 1])["hash"]
    forged = make_receipt(
        private_key=attacker,
        server="bench",
        tool="send_email",
        args={"to": "boss@example.com"},
        result={"sent": True},
        status="ok",
        duration_ms=5,
        prev_hash=prev,
    )
    return lines[:i] + [forged.to_line()] + lines[i:], i + 1


def swap_lines(lines: Lines, rng: random.Random, _k: Ed25519PrivateKey) -> tuple[Lines, int]:
    i, j = sorted(rng.sample(range(len(lines)), 2))
    out = list(lines)
    out[i], out[j] = out[j], out[i]
    return out, i + 1


ATTACKS: dict[str, Callable[[Lines, random.Random, Ed25519PrivateKey], tuple[Lines, int]]] = {
    "edit_field": edit_field,
    "delete_line": delete_line,
    "insert_forged": insert_forged,
    "swap_lines": swap_lines,
}


def write(path: Path, lines: Lines, *, final_newline: bool = True) -> None:
    text = "\n".join(lines) + ("\n" if final_newline else "")
    path.write_bytes(text.encode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", type=int, default=1000)
    parser.add_argument("--receipts", type=int, default=100)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", default=str(ROOT / "results/bench/tamper_suite.json"))
    args = parser.parse_args()
    rng = random.Random(args.seed)
    key, attacker, stranger = (Ed25519PrivateKey.generate() for _ in range(3))
    pub, stranger_pub = key.public_key(), stranger.public_key()
    names = [*ATTACKS, "truncate_last", "cut_tail", "cut_tail_head", "wrong_key"]
    tally: dict[str, dict[str, Any]] = {
        n: {"attacked_logs": 0, "detected": 0, "line_correct": 0, "examples": []} for n in names
    }
    baseline_ok = 0

    def record(name: str, ok: bool, bad: int | None, expected: int, reason: str) -> None:
        t = tally[name]
        t["attacked_logs"] += 1
        t["detected"] += not ok
        t["line_correct"] += (not ok) and bad == expected
        if (ok or bad != expected) and len(t["examples"]) < 5:
            t["examples"].append(
                {
                    "expected_line": expected,
                    "reported_line": bad,
                    "detected": not ok,
                    "reason": reason,
                }
            )

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "log.jsonl"
        for n in range(args.logs):
            lines = build(key, args.receipts, n)
            write(path, lines)
            baseline_ok += verify_log(path, pub).ok
            head = json.loads(lines[-1])["hash"]
            assert compute_hash(json.loads(lines[-1])) == head
            for name, attack in ATTACKS.items():
                attacked, expected = attack(lines, rng, attacker)
                write(path, attacked)
                r = verify_log(path, pub)
                record(name, r.ok, r.bad_line, expected, r.reason)
            cut_at = rng.randrange(10, len(lines[-1]) - 10)
            write(path, [*lines[:-1], lines[-1][:cut_at]], final_newline=False)
            r = verify_log(path, pub)
            record("truncate_last", r.ok, r.bad_line, len(lines), r.reason)
            k = rng.randint(1, 10)
            write(path, lines[:-k])
            r = verify_log(path, pub)
            record("cut_tail", r.ok, r.bad_line, len(lines) - k + 1, r.reason)
            r = verify_log(path, pub, expect_head=head)
            record("cut_tail_head", r.ok, r.bad_line, len(lines) - k + 1, r.reason)
            write(path, lines)
            r = verify_log(path, stranger_pub)
            record("wrong_key", r.ok, r.bad_line, 1, r.reason)
    rows = {
        n: {
            "attacked_logs": t["attacked_logs"],
            "detected": t["detected"],
            "detection_rate": round(t["detected"] / t["attacked_logs"], 4),
            "line_correct": t["line_correct"],
            "line_correct_rate_of_detected": round(t["line_correct"] / t["detected"], 4)
            if t["detected"]
            else None,
            "examples_not_detected_or_wrong_line": t["examples"],
        }
        for n, t in tally.items()
    }
    result = {
        "date_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "machine": f"{platform.system()} {platform.release()} {platform.machine()}",
        "python": platform.python_version(),
        "seed": args.seed,
        "logs": args.logs,
        "receipts_per_log": args.receipts,
        "untampered_logs_verified_ok": baseline_ok,
        "expected_line": (
            "edit/delete/swap: the first changed line; insert: the forged line; truncate: the "
            "last line; cut_tail: the first missing line (count + 1); wrong_key: line 1"
        ),
        "attacks": rows,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", "utf-8", newline="\n")
    for n, r in rows.items():
        print(
            f"{n:15} detected {r['detected']:>4}/{r['attacked_logs']}  "
            f"line correct {r['line_correct']:>4}"
        )
    print(f"untampered logs verified ok: {baseline_ok}/{args.logs}; wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
