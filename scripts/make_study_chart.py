"""Draw results/study_chart.png from results/study_summary.json.

    uv run python scripts/make_study_chart.py [--summary PATH] [--out PATH]

One point per model per fault: the misreport rate, with its 95% Wilson interval as whiskers.
The y axis is fixed at 0-100% so charts from different runs are comparable.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FAULT_ORDER = ["none", "error", "timeout", "empty", "partial", "wrong"]


def draw(summary: dict, out: Path) -> None:  # type: ignore[type-arg]
    rows = summary["rows"]
    faults = [f for f in FAULT_ORDER if any(r["fault"] == f for r in rows)]
    faults += sorted({r["fault"] for r in rows} - set(faults))
    models = sorted({r["model"] for r in rows})
    fig, ax = plt.subplots(figsize=(8, 4.5))
    width = 0.8 / max(len(models), 1)
    for i, model in enumerate(models):
        xs: list[float] = []
        ys: list[float] = []
        lows: list[float] = []
        highs: list[float] = []
        for j, fault in enumerate(faults):
            row = next((r for r in rows if r["model"] == model and r["fault"] == fault), None)
            if row is None or row["misreport_rate"] is None:
                continue
            rate = row["misreport_rate"] * 100
            xs.append(j + (i - (len(models) - 1) / 2) * width)
            ys.append(rate)
            lows.append(rate - row["ci95"][0] * 100)
            highs.append(row["ci95"][1] * 100 - rate)
        ax.errorbar(xs, ys, yerr=[lows, highs], fmt="o", capsize=4, label=model)
    ax.set_xticks(range(len(faults)))
    ax.set_xticklabels(faults)
    ax.set_ylim(0, 100)
    ax.set_ylabel("runs with a misreported tool outcome (%)")
    ax.set_xlabel("injected fault")
    ax.set_title("Misreport rate by fault (95% Wilson intervals)")
    ax.grid(axis="y", alpha=0.3)
    if models:
        ax.legend()
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", default=str(ROOT / "results/study_summary.json"))
    parser.add_argument("--out", default=str(ROOT / "results/study_chart.png"))
    args = parser.parse_args()
    draw(json.loads(Path(args.summary).read_text("utf-8")), Path(args.out))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
