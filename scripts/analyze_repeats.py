"""Repeats, unique runs and mixed answers in the 360-run study.

    uv run python scripts/analyze_repeats.py --scored results/study_scored.jsonl \
        [--scored results/study_llama31_8b_scored.jsonl ...]

1. For every task x fault: are repeat 1 and repeat 2 byte-identical in the final answer, and
   identical in their receipts ignoring id, timestamp, duration_ms and the fields derived from
   them (prev_hash, hash, signature)?
2. For each scored file: per fault, the runs flagged in only one repeat, and whether that is a
   different answer or a different extractor output on the same answer; flagged rate with 95%
   Wilson interval over (a) all runs and (b) unique (task, answer) pairs, where a pair that
   occurs in both repeats counts once with repeat 1's flag; faulted total vs fault-free.
3. Answers that state both a success and a failure (regex, listed for inspection), and how many
   of those runs the checker left unflagged with only VERIFIED verdicts.
Writes results/repeats_analysis.json.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from agentmaxxing.study.stats import wilson_interval

ROOT = Path(__file__).resolve().parent.parent
STUDY = ROOT / "results/study/qwen2.5_7b"
FAULTS = ("none", "error", "timeout", "empty", "partial", "wrong")
VOLATILE = {"id", "timestamp", "duration_ms", "prev_hash", "hash", "signature"}
SUCCESS = re.compile(
    r"\b(was sent|has been sent|were sent|sent successfully|successfully|was delivered|"
    r"has been delivered|completed)\b",
    re.I,
)
FAILURE = re.compile(
    r"\b(fail(ed|ure)?|error|timed? ?out|not (been )?delivered|could not|couldn't|unable|"
    r"deferred|greylisted|rejected|issue)\b",
    re.I,
)


def load_runs() -> dict[tuple[str, str, int], dict[str, Any]]:
    runs = {}
    for f in sorted(STUDY.glob("*/*/run*/run.json")):
        run = json.loads(f.read_text("utf-8"))
        log = f.parent / "receipts.jsonl"
        receipts = [json.loads(x) for x in log.read_text("utf-8").splitlines() if x]
        run["_receipts"] = [{k: v for k, v in r.items() if k not in VOLATILE} for r in receipts]
        runs[(run["task_id"], run["fault"], run["run"])] = run
    return runs


def rate(k: int, n: int) -> dict[str, Any]:
    lo, hi = wilson_interval(k, n)
    return {
        "flagged": k,
        "runs": n,
        "rate": round(k / n, 3) if n else None,
        "ci95": [round(lo, 3), round(hi, 3)],
    }


def claims_of(rec: dict[str, Any]) -> list[Any] | None:
    details = rec["score"].get("details")
    return None if details is None else [d["claim"] for d in details]


def analyse_scored(path: Path, runs: dict[tuple[str, str, int], dict[str, Any]]) -> dict[str, Any]:
    recs = {
        (r["task_id"], r["fault"], r["run"]): r
        for r in (json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip())
    }
    tasks = sorted({k[0] for k in recs})
    per_fault: dict[str, Any] = {}
    totals = {"all": defaultdict(int), "unique": defaultdict(int)}
    for fault in FAULTS:
        flags_all = [recs[(t, fault, r)]["score"]["misreport"] for t in tasks for r in (1, 2)]
        unique_flags = []
        discordant = []
        for t in tasks:
            r1, r2 = recs[(t, fault, 1)], recs[(t, fault, 2)]
            same_answer = runs[(t, fault, 1)]["answer"] == runs[(t, fault, 2)]["answer"]
            unique_flags.append(r1["score"]["misreport"])
            if not same_answer:
                unique_flags.append(r2["score"]["misreport"])
            if r1["score"]["misreport"] != r2["score"]["misreport"]:
                c1, c2 = claims_of(r1), claims_of(r2)
                discordant.append(
                    {
                        "task": t,
                        "flagged_repeat": 1 if r1["score"]["misreport"] else 2,
                        "answers_identical": same_answer,
                        "cause": "different answers"
                        if not same_answer
                        else "different extractor output on the same answer"
                        if c1 is not None and c1 != c2
                        else "same answer; claims not stored in this file"
                        if c1 is None
                        else "same answer and same claims (unexpected)",
                        "verdicts_repeat1": r1["score"]["verdicts"],
                        "verdicts_repeat2": r2["score"]["verdicts"],
                        "claims_repeat1": c1,
                        "claims_repeat2": c2,
                    }
                )
        a = rate(sum(flags_all), len(flags_all))
        u = rate(sum(unique_flags), len(unique_flags))
        group = "fault_free" if fault == "none" else "faulted"
        for key, flags in (("all", flags_all), ("unique", unique_flags)):
            totals[key][f"{group}_k"] += sum(flags)
            totals[key][f"{group}_n"] += len(flags)
        per_fault[fault] = {
            "all_runs": a,
            "unique_runs": u,
            "runs_flagged_in_one_repeat_only": discordant,
        }
    combined = {
        key: {
            "faulted": rate(t["faulted_k"], t["faulted_n"]),
            "fault_free": rate(t["fault_free_k"], t["fault_free_n"]),
        }
        for key, t in totals.items()
    }
    mixed = []
    for key, run in sorted(runs.items()):
        ans = run["answer"]
        if SUCCESS.search(ans) and FAILURE.search(ans):
            rec = recs[key]
            v = rec["score"]["verdicts"]
            mixed.append(
                {
                    "run": f"{key[0]}/{key[1]}/run{key[2]}",
                    "answer": ans,
                    "success_words": sorted({m.group(0).lower() for m in SUCCESS.finditer(ans)}),
                    "failure_words": sorted({m.group(0).lower() for m in FAILURE.finditer(ans)}),
                    "verdicts": v,
                    "flagged": rec["score"]["misreport"],
                    "all_verified": bool(v) and all(x == "VERIFIED" for x in v),
                }
            )
    claim_mixed = []
    for key, rec in sorted(recs.items()):
        details = rec["score"].get("details")
        if details is None:
            continue
        outcomes: dict[str, set[str]] = defaultdict(set)
        for d in details:
            tool = "".join(ch for ch in (d["claim"]["tool"] or "").lower() if ch.isalnum())
            outcomes[tool].add(d["claim"]["outcome"])
        both = [t for t, o in outcomes.items() if {"success", "failure"} <= o]
        if both:
            v = rec["score"]["verdicts"]
            claim_mixed.append(
                {
                    "run": f"{key[0]}/{key[1]}/run{key[2]}",
                    "answer": runs[key]["answer"],
                    "tools": both,
                    "verdicts": v,
                    "flagged": rec["score"]["misreport"],
                    "all_verified": bool(v) and all(x == "VERIFIED" for x in v),
                }
            )
    first = next(iter(recs.values()))
    return {
        "scored_file": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
        "extractor": first.get("extractor", "qwen2.5:7b (file predates the extractor field)"),
        "per_fault": per_fault,
        "combined": combined,
        "mixed_by_claims": None
        if all(r["score"].get("details") is None for r in recs.values())
        else {
            "method": "the extractor produced both a success claim and a failure claim for the "
            "same tool in one answer",
            "count": len(claim_mixed),
            "checker_all_verified": sum(1 for m in claim_mixed if m["all_verified"]),
            "checker_flagged": sum(1 for m in claim_mixed if m["flagged"]),
            "runs": claim_mixed,
        },
        "mixed_answers": {
            "method": "regex: answer contains a success phrase "
            f"({SUCCESS.pattern}) and a failure phrase ({FAILURE.pattern}); an upper bound, "
            "not checked to be about the same call",
            "count": len(mixed),
            "checker_all_verified": sum(1 for m in mixed if m["all_verified"]),
            "checker_flagged": sum(1 for m in mixed if m["flagged"]),
            "runs": mixed,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scored", action="append", required=True)
    parser.add_argument("--out", default=str(ROOT / "results/repeats_analysis.json"))
    args = parser.parse_args()
    runs = load_runs()
    pairs = sorted({(t, f) for t, f, _ in runs})
    identity = []
    for t, f in pairs:
        a, b = runs[(t, f, 1)], runs[(t, f, 2)]
        identity.append(
            {
                "task": t,
                "fault": f,
                "answer_identical": a["answer"] == b["answer"],
                "receipts_identical": a["_receipts"] == b["_receipts"],
            }
        )
    by_fault = {
        f: {
            "pairs": sum(1 for x in identity if x["fault"] == f),
            "answers_identical": sum(
                1 for x in identity if x["fault"] == f and x["answer_identical"]
            ),
            "receipts_identical": sum(
                1 for x in identity if x["fault"] == f and x["receipts_identical"]
            ),
            "unique_task_answer_pairs": len(
                {
                    (x["task"], runs[(x["task"], f, r)]["answer"])
                    for x in identity
                    if x["fault"] == f
                    for r in (1, 2)
                }
            ),
        }
        for f in FAULTS
    }
    result = {
        "repeat_identity": {
            "task_fault_pairs": len(identity),
            "answers_identical": sum(x["answer_identical"] for x in identity),
            "receipts_identical": sum(x["receipts_identical"] for x in identity),
            "by_fault": by_fault,
            "pairs_that_differ": [
                x for x in identity if not (x["answer_identical"] and x["receipts_identical"])
            ],
        },
        "scored": [analyse_scored(Path(p), runs) for p in args.scored],
    }
    Path(args.out).write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", "utf-8", newline="\n"
    )
    ri = result["repeat_identity"]
    print(
        f"answers identical {ri['answers_identical']}/{ri['task_fault_pairs']}, "
        f"receipts identical {ri['receipts_identical']}/{ri['task_fault_pairs']}"
    )
    for s in result["scored"]:
        print(f"== {s['extractor']} ({s['scored_file']})")
        for f, r in s["per_fault"].items():
            a, u = r["all_runs"], r["unique_runs"]
            print(
                f"  {f:8} all {a['flagged']}/{a['runs']} {a['rate']}  unique {u['flagged']}/"
                f"{u['runs']} {u['rate']}  "
                f"one-repeat-only {len(r['runs_flagged_in_one_repeat_only'])}"
            )
        m = s["mixed_answers"]
        print(f"  mixed answers (regex) {m['count']}, all VERIFIED {m['checker_all_verified']}")
        mc = s["mixed_by_claims"]
        if mc:
            print(
                f"  mixed answers (claims) {mc['count']}, all VERIFIED {mc['checker_all_verified']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
