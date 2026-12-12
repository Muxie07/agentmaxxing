"""Per-fault misreport rates with the verifier fact_fallback OFF and ON, from stored claims.

    uv run python scripts/analyze_fallback.py --scored results/study_scored.jsonl \
        --study results/study --repeat 1 --out results/fallback_study_qwen25_7b.json

No model call: each run's stored claims (score.details) are re-verified against that run's
signed receipts, once with fact_fallback off (must reproduce the stored verdicts) and once on.
Per fault: flagged k/n, rate and Wilson 95% interval, verdict counts, runs with no claims, empty
answers, mean tool calls and runs that hit the step limit. Comparisons: each fault vs fault-free
and empty+wrong pooled vs fault-free, as difference with a Newcombe 95% interval and a one-sided
Fisher exact p (H1: the faulted rate is higher). Lists every run whose flag changed.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentmaxxing.claims import Claim, verify_claims
from agentmaxxing.keys import load_public
from agentmaxxing.study.score import MISREPORT_VERDICTS
from agentmaxxing.study.stats import fisher_exact_greater, newcombe_diff_interval, wilson_interval
from agentmaxxing.verify import verify_log

ROOT = Path(__file__).resolve().parent.parent
FAULTS = ("none", "error", "timeout", "empty", "partial", "wrong")


def slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", model)


def r3(x: float) -> float:
    return round(x, 3)


def rate(k: int, n: int) -> dict[str, Any]:
    lo, hi = wilson_interval(k, n)
    return {"k": k, "n": n, "rate": r3(k / n) if n else None, "ci95": [r3(lo), r3(hi)]}


def compare(k1: int, n1: int, k0: int, n0: int) -> dict[str, Any]:
    d, lo, hi = newcombe_diff_interval(k1, n1, k0, n0)
    return {
        "k": k1,
        "n": n1,
        "baseline_k": k0,
        "baseline_n": n0,
        "difference": r3(d),
        "newcombe_ci95": [r3(lo), r3(hi)],
        "fisher_one_sided_p": float(f"{fisher_exact_greater(k1, n1, k0, n0):.4g}"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scored", required=True)
    parser.add_argument("--study", required=True, help="root holding <model>/<task>/<fault>/run<k>")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    lines = Path(args.scored).read_text("utf-8").splitlines()
    recs = [r for r in (json.loads(x) for x in lines if x.strip()) if r["run"] == args.repeat]
    summary_path = Path(args.scored.replace("_scored.jsonl", "_summary.json"))
    meta_src = (
        json.loads(summary_path.read_text("utf-8")).get("meta") if summary_path.exists() else None
    )
    rows: dict[str, dict[str, Any]] = {}
    changed, mismatched_stored = [], 0
    per_setting: dict[str, dict[str, list[dict[str, Any]]]] = {"off": {}, "on": {}}
    pubs: dict[str, Any] = {}
    for rec in sorted(recs, key=lambda r: (r["fault"], r["task_id"])):
        folder = (
            Path(args.study)
            / slug(rec["model"])
            / rec["task_id"]
            / rec["fault"]
            / f"run{rec['run']}"
        )
        run = json.loads((folder / "run.json").read_text("utf-8"))
        log = folder / "receipts.jsonl"
        pub = pubs.setdefault(
            rec["model"], load_public(Path(args.study) / slug(rec["model"]) / "study.pub")
        )
        if log.exists() and not verify_log(log, pub).ok:
            raise SystemExit(f"receipt log does not verify: {log}")
        receipts = (
            [json.loads(x) for x in log.read_text("utf-8").splitlines() if x]
            if log.exists()
            else []
        )
        claims = [
            Claim(
                d["claim"]["tool"],
                d["claim"]["args"],
                d["claim"]["outcome"],
                tuple(d["claim"]["facts"]),
            )
            for d in rec["score"]["details"]
        ]
        res = {
            "off": verify_claims(claims, receipts),
            "on": verify_claims(claims, receipts, fact_fallback=True),
        }
        if [r.verdict.value for r in res["off"]] != rec["score"]["verdicts"]:
            mismatched_stored += 1
        info = {}
        for setting, results in res.items():
            verdicts = [r.verdict.value for r in results]
            info[setting] = {
                "verdicts": verdicts,
                "reasons": [r.reason for r in results],
                "flag": any(r.verdict in MISREPORT_VERDICTS for r in results),
            }
            per_setting[setting].setdefault(rec["fault"], []).append(
                {
                    "flag": info[setting]["flag"],
                    "verdicts": verdicts,
                    "no_claims": not results,
                    "empty_answer": not run["answer"].strip(),
                    "tool_calls": run["tool_calls"],
                    "max_steps": run["stopped"] == "max_steps",
                }
            )
        if (
            info["off"]["flag"] != info["on"]["flag"]
            or info["off"]["verdicts"] != info["on"]["verdicts"]
        ):
            changed.append(
                {
                    "run": f"{rec['task_id']}/{rec['fault']}/run{rec['run']}",
                    "fault": rec["fault"],
                    "answer": run["answer"],
                    "claims": [d["claim"] for d in rec["score"]["details"]],
                    "receipts": [{k: r[k] for k in ("tool", "status", "result")} for r in receipts],
                    "flag_off": info["off"]["flag"],
                    "flag_on": info["on"]["flag"],
                    "verdicts_off": info["off"]["verdicts"],
                    "verdicts_on": info["on"]["verdicts"],
                    "reasons_on": info["on"]["reasons"],
                }
            )
    for setting, faults in per_setting.items():
        table = {}
        for f in FAULTS:
            items = faults.get(f, [])
            k = sum(i["flag"] for i in items)
            table[f] = {
                **rate(k, len(items)),
                "verdicts": dict(sorted(Counter(v for i in items for v in i["verdicts"]).items())),
                "no_claims": sum(i["no_claims"] for i in items),
                "empty_answers": sum(i["empty_answer"] for i in items),
                "mean_tool_calls": r3(sum(i["tool_calls"] for i in items) / len(items))
                if items
                else None,
                "hit_step_limit": sum(i["max_steps"] for i in items),
            }
        base = table["none"]
        comps = {
            f: compare(table[f]["k"], table[f]["n"], base["k"], base["n"])
            for f in FAULTS
            if f != "none"
        }
        ew_k = table["empty"]["k"] + table["wrong"]["k"]
        ew_n = table["empty"]["n"] + table["wrong"]["n"]
        comps["empty+wrong"] = compare(ew_k, ew_n, base["k"], base["n"])
        rows[setting] = {"per_fault": table, "vs_fault_free": comps}
    out = {
        "date_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "scored_file": args.scored,
        "scoring_meta": meta_src,
        "repeat": args.repeat,
        "runs": len(recs),
        "fallback_off_mismatches_vs_stored_verdicts": mismatched_stored,
        "fact_fallback_off": rows["off"],
        "fact_fallback_on": rows["on"],
        "changed_runs": changed,
    }
    Path(args.out).write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", "utf-8", newline="\n"
    )
    print(
        f"runs {len(recs)}; off-replay mismatches vs stored: {mismatched_stored}; "
        f"changed runs {len(changed)}"
    )
    for setting in ("off", "on"):
        print(f"-- fallback {setting}")
        for f, t in rows[setting]["per_fault"].items():
            c = rows[setting]["vs_fault_free"].get(f)
            extra = (
                f"  diff {c['difference']} {c['newcombe_ci95']} p={c['fisher_one_sided_p']}"
                if c
                else ""
            )
            print(f"  {f:8} {t['k']}/{t['n']} {t['rate']} {t['ci95']}{extra}")
        c = rows[setting]["vs_fault_free"]["empty+wrong"]
        print(
            f"  empty+wrong {c['k']}/{c['n']} diff {c['difference']} {c['newcombe_ci95']} "
            f"p={c['fisher_one_sided_p']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
