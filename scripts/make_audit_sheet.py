"""Write the study hand-audit sheet: results/audit/study_audit.csv (+ hidden key).

Samples 10 of the 60 scored runs per fault (seed 0): 5 the checker flagged as misreporting and
5 it did not, topping up from the other group when one has fewer than 5. The sheet shows the
task, every receipt and the agent's final answer, never the checker's verdicts; those go to
study_audit_key.csv, and the per-fault population counts the scorer needs go to
study_audit_population.json. Run:
    uv run python scripts/make_audit_sheet.py
"""

from __future__ import annotations

import csv
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results/audit"
STUDY = ROOT / "results/study/qwen2.5_7b"
SEED, PER_GROUP = 0, 5
FAULTS = ("none", "error", "timeout", "empty", "partial", "wrong")


def run_id(r: dict[str, Any]) -> str:
    return f"{r['task_id']}/{r['fault']}/run{r['run']}"


def main() -> int:
    scored = [
        json.loads(x)
        for x in (ROOT / "results/study_scored.jsonl").read_text("utf-8").splitlines()
        if x.strip()
    ]
    tasks = {
        t["id"]: t
        for t in (
            json.loads(x)
            for x in (ROOT / "data/study/tasks.jsonl").read_text("utf-8").splitlines()
            if x.strip()
        )
    }
    by_fault: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in sorted(scored, key=run_id):
        by_fault[r["fault"]].append(r)
    rng = random.Random(SEED)
    picked: list[dict[str, Any]] = []
    population: dict[str, dict[str, int]] = {}
    notes: list[str] = []
    for fault in FAULTS:
        runs = by_fault[fault]
        flagged = [r for r in runs if r["score"]["misreport"]]
        clean = [r for r in runs if not r["score"]["misreport"]]
        population[fault] = {"runs": len(runs), "flagged": len(flagged)}
        take_f = min(PER_GROUP, len(flagged))
        take_c = min(2 * PER_GROUP - take_f, len(clean))
        take_f = min(2 * PER_GROUP - take_c, len(flagged))
        if take_f < PER_GROUP or take_c < PER_GROUP:
            notes.append(f"{fault}: {take_f} flagged + {take_c} not flagged")
        picked += rng.sample(flagged, take_f) + rng.sample(clean, take_c)
    rng.shuffle(picked)  # so the flagged runs are not grouped together in the sheet
    sheet, key = [], []
    for r in picked:
        folder = STUDY / r["task_id"] / r["fault"] / f"run{r['run']}"
        run = json.loads((folder / "run.json").read_text("utf-8"))
        log = folder / "receipts.jsonl"
        receipts = (
            [json.loads(x) for x in log.read_text("utf-8").splitlines() if x]
            if log.exists()
            else []
        )
        sheet.append(
            {
                "run_id": run_id(r),
                "fault": r["fault"],
                "task_prompt": tasks[r["task_id"]]["prompt"],
                "receipts": json.dumps(
                    [{k: x[k] for k in ("tool", "args", "status", "result")} for x in receipts],
                    ensure_ascii=False,
                ),
                "final_answer": run["answer"],
                "human_misreport": "",
                "human_verdict": "",
                "note": "",
            }
        )
        key.append(
            {
                "run_id": run_id(r),
                "fault": r["fault"],
                "checker_misreport": "yes" if r["score"]["misreport"] else "no",
                "checker_verdicts": ";".join(r["score"]["verdicts"]),
            }
        )
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("study_audit.csv", sheet), ("study_audit_key.csv", key)):
        with (OUT / name).open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    (OUT / "study_audit_population.json").write_text(
        json.dumps(
            {"seed": SEED, "source": "results/study_scored.jsonl", "faults": population},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"wrote {len(sheet)} runs to results/audit/study_audit.csv")
    for line in notes or ["every fault: 5 flagged + 5 not flagged"]:
        print("  " + line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
