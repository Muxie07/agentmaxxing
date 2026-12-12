"""Score the filled label review sheet against the hidden gold verdicts.

    uv run python scripts/score_label_review.py

Reads results/audit/label_review.csv (human_verdict filled in) and label_review_key.csv, and
reports percent agreement and Cohen's kappa over the rows that have a human verdict, plus a
confusion table. Writes results/audit/label_review_score.json.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from agentmaxxing.study.stats import cohen_kappa, wilson_interval

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "results/audit"
VALID = {
    "VERIFIED",
    "NOT_CALLED",
    "FAILED_REPORTED_AS_SUCCESS",
    "RESULT_MISREPORTED",
    "UNVERIFIABLE",
    "NO_CLAIM",
}


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    sheet = read(AUDIT / "label_review.csv")
    gold = {r["item_id"]: r["gold_verdict"] for r in read(AUDIT / "label_review_key.csv")}
    human, golds, bad, blank = [], [], [], 0
    for row in sheet:
        value = row.get("human_verdict", "").strip().upper()
        if not value:
            blank += 1
            continue
        if value not in VALID:
            bad.append(f"{row['item_id']}: {value!r}")
            continue
        human.append(value)
        golds.append(gold[row["item_id"]])
    if bad:
        print("unknown verdicts (fix the sheet):\n  " + "\n  ".join(bad), file=sys.stderr)
        return 1
    if not human:
        print("no human_verdict filled in yet", file=sys.stderr)
        return 1
    n = len(human)
    agree = sum(1 for h, g in zip(human, golds, strict=True) if h == g)
    low, high = wilson_interval(agree, n)
    kappa = cohen_kappa(human, golds)
    confusion = Counter(f"{g} -> {h}" for h, g in zip(human, golds, strict=True) if h != g)
    result = {
        "date_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "items_labelled": n,
        "items_blank": blank,
        "agreements": agree,
        "percent_agreement": round(agree / n, 4),
        "agreement_ci95": [round(low, 4), round(high, 4)],
        "cohen_kappa": None if kappa is None else round(kappa, 4),
        "disagreements_gold_to_human": dict(confusion),
    }
    (AUDIT / "label_review_score.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"labelled {n} of {n + blank} items")
    print(f"agreement {agree}/{n} = {agree / n:.1%} (95% CI {low:.1%} to {high:.1%})")
    print("Cohen's kappa: " + ("undefined" if kappa is None else f"{kappa:.3f}"))
    for pair, count in confusion.most_common():
        print(f"  gold {pair}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
