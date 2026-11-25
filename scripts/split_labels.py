"""Split data/labels/examples.jsonl into dev (60) and held-out (50), stratified by verdict.

Seed 0. Prompt and matcher changes are tuned on dev only; the M4 gate is judged on held-out.
Labels are never edited. Run: uv run python scripts/split_labels.py
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    rows = [
        json.loads(ln)
        for ln in (ROOT / "data/labels/examples.jsonl").read_text("utf-8").splitlines()
        if ln.strip()
    ]
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        key = row["claims"][0]["verdict"] if row["claims"] else "NO_CLAIM"
        groups[key].append(row)
    rng = random.Random(0)
    dev: list[dict] = []
    held: list[dict] = []
    for key in sorted(groups):
        items = sorted(groups[key], key=lambda r: r["id"])
        rng.shuffle(items)
        cut = round(len(items) * 60 / 110)
        dev += items[:cut]
        held += items[cut:]
    for name, part in (("dev", dev), ("heldout", held)):
        part.sort(key=lambda r: r["id"])
        text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part)
        (ROOT / f"data/labels/{name}.jsonl").write_text(text, encoding="utf-8", newline="\n")
        print(name, len(part))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
