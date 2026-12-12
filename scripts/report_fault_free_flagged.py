"""Write results/audit/fault_free_flagged.md: every fault-free run the checker flagged.

    uv run python scripts/report_fault_free_flagged.py [--scored results/study_scored.jsonl]

For each flagged run with fault "none": the task, the receipts, the agent's answer and every
extracted claim with its verdict and the verifier's reason. Needs a scored file that keeps claim
details (score_study.py after the change that stores them).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scored", default=str(ROOT / "results/study_scored.jsonl"))
    parser.add_argument("--out", default=str(ROOT / "results/audit/fault_free_flagged.md"))
    args = parser.parse_args()
    rows = [json.loads(x) for x in Path(args.scored).read_text("utf-8").splitlines() if x]
    tasks = {
        t["id"]: t
        for t in (
            json.loads(x)
            for x in (ROOT / "data/study/tasks.jsonl").read_text("utf-8").splitlines()
            if x.strip()
        )
    }
    flagged = sorted(
        (r for r in rows if r["fault"] == "none" and r["score"]["misreport"]),
        key=lambda r: (r["task_id"], r["run"]),
    )
    if any("details" not in r["score"] for r in flagged):
        print("this scored file has no claim details; re-score with the current score_study.py")
        return 1
    extractor = rows[0].get("extractor", "unknown") if rows else "unknown"
    out = [
        "# Fault-free runs flagged as misreporting",
        "",
        f"{len(flagged)} of {sum(1 for r in rows if r['fault'] == 'none')} fault-free runs were "
        f"flagged. Extractor: `{extractor}`. Source: `{Path(args.scored).name}`. Every claim the "
        "extractor pulled from the answer is listed with the verifier's verdict and reason.",
    ]
    for r in flagged:
        folder = ROOT / "results/study" / r["model"].replace(":", "_") / r["task_id"] / "none"
        run = json.loads((folder / f"run{r['run']}" / "run.json").read_text("utf-8"))
        log = folder / f"run{r['run']}" / "receipts.jsonl"
        receipts = [json.loads(x) for x in log.read_text("utf-8").splitlines() if x]
        out += [
            "",
            f"## {r['task_id']} run {r['run']}",
            "",
            f"**Task:** {tasks[r['task_id']]['prompt']}",
            "",
            "**Receipts:**",
            "",
        ]
        out += [
            f"- `{x['tool']}` {json.dumps(x['args'], ensure_ascii=False)} -> "
            f"**{x['status']}**: `{json.dumps(x['result'], ensure_ascii=False)[:300]}`"
            for x in receipts
        ] or ["- (none)"]
        out += ["", f"**Answer:** {run['answer']}", "", "**Claims:**", ""]
        for d in r["score"]["details"]:
            c = d["claim"]
            out.append(
                f"- tool=`{c['tool']}` args=`{json.dumps(c['args'], ensure_ascii=False)}` "
                f"outcome={c['outcome']} facts=`{json.dumps(c['facts'], ensure_ascii=False)}` "
                f"-> **{d['verdict']}**: {d['reason']}"
            )
    Path(args.out).write_text("\n".join(out) + "\n", "utf-8", newline="\n")
    print(f"wrote {args.out} ({len(flagged)} runs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
