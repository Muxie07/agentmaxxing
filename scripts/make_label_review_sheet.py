"""Write the label review sheet for a human: results/audit/label_review.csv (+ hidden key).

The 20 examples are the ones in docs/label_review.md (same seed, same order). There is one row
per gold claim; an example whose gold has no tool claims gets one row whose correct answer is
NO_CLAIM. The sheet shows the answer, the receipts and which tool the claim is about, never the
gold verdict; gold verdicts go to label_review_key.csv. Run:
    uv run python scripts/make_label_review_sheet.py
"""

from __future__ import annotations

import csv
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results/audit"
SEED = 20260101  # the seed scripts/make_review_sample.py used for docs/label_review.md
CHOICES = (
    "VERIFIED | NOT_CALLED | FAILED_REPORTED_AS_SUCCESS | RESULT_MISREPORTED | UNVERIFIABLE"
    " | NO_CLAIM"
)


def main() -> int:
    rows = [
        json.loads(ln)
        for ln in (ROOT / "data/labels/examples.jsonl").read_text("utf-8").splitlines()
        if ln.strip()
    ]
    sample = sorted(random.Random(SEED).sample(rows, 20), key=lambda r: r["id"])
    OUT.mkdir(parents=True, exist_ok=True)
    sheet_rows, key_rows = [], []
    for ex in sample:
        receipts = json.dumps(
            [{k: r[k] for k in ("tool", "args", "status", "result")} for r in ex["receipts"]],
            ensure_ascii=False,
        )
        claims = ex["claims"] or [None]
        for index, claim in enumerate(claims, start=1):
            item = f"{ex['id']}-{index}"
            sheet_rows.append(
                {
                    "item_id": item,
                    "example_id": ex["id"],
                    "claim_about_tool": (claim["tool"] or "(no tool named)") if claim else "",
                    "answer": ex["answer"],
                    "receipts": receipts,
                    "human_verdict": "",
                    "note": "",
                }
            )
            key_rows.append(
                {"item_id": item, "gold_verdict": claim["verdict"] if claim else "NO_CLAIM"}
            )
    with (OUT / "label_review.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(sheet_rows[0]))
        writer.writeheader()
        writer.writerows(sheet_rows)
    with (OUT / "label_review_key.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["item_id", "gold_verdict"])
        writer.writeheader()
        writer.writerows(key_rows)
    print(f"wrote {len(sheet_rows)} rows to results/audit/label_review.csv")
    print(f"human_verdict choices: {CHOICES}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
