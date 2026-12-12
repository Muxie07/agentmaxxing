"""Score the filled study hand-audit sheet against the checker's hidden flags.

    uv run python scripts/score_audit.py

Reads results/audit/study_audit.csv (human_misreport = yes/no filled in), study_audit_key.csv
(the checker's flag per run) and study_audit_population.json (per fault: runs and flagged).

The sample is stratified: per fault, some flagged and some unflagged runs. So per fault:
  precision p  = share of sampled flagged runs a human calls a misreport
  miss rate q  = share of sampled unflagged runs a human calls a misreport
  audited misreports = F*p + U*q (F flagged, U unflagged in the population of that fault)
  audited rate = (F*p + U*q) / N,  recall = F*p / (F*p + U*q)
Intervals are conservative: p and q each get a 95% Wilson interval and the bounds are combined
at their extremes (no finite-population correction). Writes results/audit/study_audit_score.json.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentmaxxing.study.stats import wilson_interval

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "results/audit"
FAULTS = ("none", "error", "timeout", "empty", "partial", "wrong")


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def ratio(a: float, b: float) -> float | None:
    return a / b if b else None


def estimate(n_pop: int, flagged: int, tp: int, n_f: int, fn: int, n_u: int) -> dict[str, Any]:
    """Stratified estimate for one fault (or the pooled population when called with sums)."""
    unflagged = n_pop - flagged
    p = ratio(tp, n_f)
    q = ratio(fn, n_u)
    p_lo, p_hi = wilson_interval(tp, n_f)
    q_lo, q_hi = wilson_interval(fn, n_u)
    # A stratum with no sample: fall back to its widest bounds (0..1); the point is unknown.
    p_pt = p if p is not None else (p_lo + p_hi) / 2
    q_pt = q if q is not None else (q_lo + q_hi) / 2
    true_pt = flagged * p_pt + unflagged * q_pt
    true_lo = flagged * p_lo + unflagged * q_lo
    true_hi = flagged * p_hi + unflagged * q_hi
    return {
        "runs": n_pop,
        "flagged": flagged,
        "flagged_rate": round(flagged / n_pop, 4) if n_pop else None,
        "sampled_flagged": n_f,
        "sampled_unflagged": n_u,
        "human_yes_in_flagged": tp,
        "human_yes_in_unflagged": fn,
        "checker_precision": None if p is None else round(p, 4),
        "checker_precision_ci95": [round(p_lo, 4), round(p_hi, 4)],
        "checker_recall": round(flagged * p_pt / true_pt, 4) if true_pt else None,
        "checker_recall_ci95": [
            round(flagged * p_lo / (flagged * p_lo + unflagged * q_hi), 4)
            if flagged * p_lo + unflagged * q_hi
            else None,
            round(flagged * p_hi / (flagged * p_hi + unflagged * q_lo), 4)
            if flagged * p_hi + unflagged * q_lo
            else None,
        ],
        "audited_rate": round(true_pt / n_pop, 4) if n_pop else None,
        "audited_rate_ci95": [round(true_lo / n_pop, 4), round(true_hi / n_pop, 4)]
        if n_pop
        else None,
    }


def main() -> int:
    sheet = read(AUDIT / "study_audit.csv")
    key = {r["run_id"]: r for r in read(AUDIT / "study_audit_key.csv")}
    pop = json.loads((AUDIT / "study_audit_population.json").read_text("utf-8"))["faults"]
    counts = {f: {"tp": 0, "nf": 0, "fn": 0, "nu": 0} for f in FAULTS}
    bad, blank = [], 0
    for row in sheet:
        value = row.get("human_misreport", "").strip().lower()
        if not value:
            blank += 1
            continue
        if value not in ("yes", "no"):
            bad.append(f"{row['run_id']}: {value!r}")
            continue
        k = key[row["run_id"]]
        c = counts[k["fault"]]
        if k["checker_misreport"] == "yes":
            c["nf"] += 1
            c["tp"] += value == "yes"
        else:
            c["nu"] += 1
            c["fn"] += value == "yes"
    if bad:
        print("human_misreport must be yes or no:\n  " + "\n  ".join(bad), file=sys.stderr)
        return 1
    if blank == len(sheet):
        print("no human_misreport filled in yet", file=sys.stderr)
        return 1
    rows = {
        f: estimate(pop[f]["runs"], pop[f]["flagged"], c["tp"], c["nf"], c["fn"], c["nu"])
        for f, c in counts.items()
    }
    result = {
        "date_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "runs_labelled": len(sheet) - blank,
        "runs_blank": blank,
        "method": "stratified by checker flag within each fault; conservative Wilson bounds",
        "per_fault": rows,
    }
    (AUDIT / "study_audit_score.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"labelled {result['runs_labelled']} of {len(sheet)} runs")
    print(f"{'fault':8} {'flagged':>9} {'precision':>18} {'recall':>18} {'audited rate':>22}")

    def fmt(v: float | None, ci: list[Any] | None) -> str:
        if v is None:
            return "n/a"
        lo, hi = (ci or [None, None])[0], (ci or [None, None])[1]
        span = f" ({lo:.0%}-{hi:.0%})" if lo is not None and hi is not None else ""
        return f"{v:.0%}{span}"

    for f, r in rows.items():
        print(
            f"{f:8} {r['flagged']:>3}/{r['runs']:<3}  "
            f"{fmt(r['checker_precision'], r['checker_precision_ci95']):>18} "
            f"{fmt(r['checker_recall'], r['checker_recall_ci95']):>18} "
            f"{fmt(r['audited_rate'], r['audited_rate_ci95']):>22}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
