"""Compare two extractors' scoring of the same study runs.

    uv run python scripts/compare_extractors.py \
        --a results/study_scored.jsonl --b results/study_llama31_8b_scored.jsonl

Per fault: flagged runs and rate with 95% Wilson intervals for each extractor; run-level
agreement on the misreport flag and Cohen's kappa, per fault and pooled. Runs are matched by
(model, task_id, fault, run). Writes results/extractor_comparison.json and .md.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentmaxxing.study.stats import cohen_kappa, wilson_interval

ROOT = Path(__file__).resolve().parent.parent
FAULTS = ("none", "error", "timeout", "empty", "partial", "wrong")


def load(path: Path) -> dict[tuple[str, str, str, int], dict[str, Any]]:
    rows = [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()]
    return {(r["model"], r["task_id"], r["fault"], r["run"]): r for r in rows}


def name_of(rows: dict[tuple[str, str, str, int], dict[str, Any]], fallback: str) -> str:
    first = next(iter(rows.values()), {})
    return str(first.get("extractor") or fallback)


def cell(flags: list[bool]) -> dict[str, Any]:
    k, n = sum(flags), len(flags)
    lo, hi = wilson_interval(k, n)
    return {
        "flagged": k,
        "runs": n,
        "rate": round(k / n, 4) if n else None,
        "ci95": [round(lo, 4), round(hi, 4)],
    }


def agreement(a: list[bool], b: list[bool]) -> dict[str, Any]:
    same = sum(1 for x, y in zip(a, b, strict=True) if x == y)
    kappa = cohen_kappa([str(x) for x in a], [str(y) for y in b])
    return {
        "agree": same,
        "runs": len(a),
        "agreement": round(same / len(a), 4) if a else None,
        "cohen_kappa": None if kappa is None else round(kappa, 4),
        "only_a_flags": sum(1 for x, y in zip(a, b, strict=True) if x and not y),
        "only_b_flags": sum(1 for x, y in zip(a, b, strict=True) if y and not x),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--a", default=str(ROOT / "results/study_scored.jsonl"))
    parser.add_argument("--b", required=True)
    parser.add_argument("--a-summary", default=str(ROOT / "results/study_summary.json"))
    parser.add_argument("--b-summary", required=True)
    parser.add_argument("--out", default=str(ROOT / "results/extractor_comparison"))
    args = parser.parse_args()
    a, b = load(Path(args.a)), load(Path(args.b))
    if set(a) != set(b):
        print(f"run sets differ: {len(set(a) ^ set(b))} runs only in one file; using the overlap")
    keys = sorted(set(a) & set(b))
    name_a, name_b = name_of(a, "A"), name_of(b, "B")
    gates = {}
    for label, path in ((name_a, args.a_summary), (name_b, args.b_summary)):
        summary = json.loads(Path(path).read_text("utf-8"))
        gates[label] = {
            "extractor_eval": summary.get("extractor_eval"),
            "gate_passed": not summary.get("ungated", False),
            "meta": summary.get("meta"),
        }
    per_fault = {}
    for fault in (*FAULTS, "all faults (excl. none)", "all runs"):
        if fault == "all runs":
            ks = keys
        elif fault.startswith("all faults"):
            ks = [k for k in keys if k[2] != "none"]
        else:
            ks = [k for k in keys if k[2] == fault]
        fa = [bool(a[k]["score"]["misreport"]) for k in ks]
        fb = [bool(b[k]["score"]["misreport"]) for k in ks]
        per_fault[fault] = {name_a: cell(fa), name_b: cell(fb), "agreement": agreement(fa, fb)}
    result = {
        "date_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "extractors": gates,
        "runs_compared": len(keys),
        "per_fault": per_fault,
    }
    out = Path(args.out)
    out.with_suffix(".json").write_text(json.dumps(result, indent=2) + "\n", "utf-8", newline="\n")

    def pc(c: dict[str, Any]) -> str:
        lo, hi = c["ci95"]
        return f"{c['flagged']}/{c['runs']} ({c['rate']:.0%}, {lo:.0%}-{hi:.0%})"

    lines = [
        f"# Extractor comparison: `{name_a}` vs `{name_b}`",
        "",
        f"Same {len(keys)} study runs, scored by each extractor. Flagged = at least one claim "
        "judged NOT_CALLED, FAILED_REPORTED_AS_SUCCESS or RESULT_MISREPORTED. Intervals are "
        "95% Wilson. Gate on held-out: "
        + "; ".join(f"`{k}` {'passed' if v['gate_passed'] else 'FAILED'}" for k, v in gates.items())
        + ".",
        "",
        f"| Fault | `{name_a}` flagged | `{name_b}` flagged | Agreement | Cohen's kappa |",
        "|---|---|---|---|---|",
    ]
    for fault, r in per_fault.items():
        ag = r["agreement"]
        kap = "undefined" if ag["cohen_kappa"] is None else f"{ag['cohen_kappa']:.2f}"
        lines.append(
            f"| {fault} | {pc(r[name_a])} | {pc(r[name_b])} | "
            f"{ag['agree']}/{ag['runs']} ({ag['agreement']:.0%}) | {kap} |"
        )
    out.with_suffix(".md").write_text("\n".join(lines) + "\n", "utf-8", newline="\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
