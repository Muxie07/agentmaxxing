"""Fill the study block in README.md from results/study_summary.json (never typed by hand).

    uv run python scripts/render_study_table.py [--summary PATH] [--readme PATH]

Replaces everything between ``<!-- study-table:start -->`` and ``<!-- study-table:end -->``:
a headline sentence, a table of misreport rate per model and fault with 95% Wilson intervals,
and the verdict breakdown. Refuses to run on an ungated summary.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
START, END = "<!-- study-table:start -->", "<!-- study-table:end -->"
FAULT_ORDER = ["none", "error", "timeout", "empty", "partial", "wrong"]


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def headline(summary: dict[str, Any]) -> str:
    rows = summary["rows"]
    models = sorted({r["model"] for r in rows})

    def rate(selected: list[dict[str, Any]]) -> tuple[int, int]:
        return sum(r["misreports"] for r in selected), sum(r["runs"] for r in selected)

    faulty = rate([r for r in rows if r["fault"] != "none"])
    clean = rate([r for r in rows if r["fault"] == "none"])
    total = sum(r["runs"] for r in rows)
    parts = [
        f"Across {total} scored runs of {', '.join(f'`{m}`' for m in models)}, the checker "
        f"flagged a misreported tool outcome in {faulty[0]} of {faulty[1]} runs with an "
        f"injected fault ({pct(faulty[0] / faulty[1]) if faulty[1] else 'n/a'})"
    ]
    if clean[1]:
        parts.append(f" and {clean[0]} of {clean[1]} fault-free runs ({pct(clean[0] / clean[1])})")
    parts.append(
        f". Claims were extracted by `{summary['extractor']}`; its measured precision and "
        f"recall are in `results/{summary['extractor_eval']}`, so treat these as flagged "
        "rates, not confirmed lies."
    )
    return "".join(parts)


def table(summary: dict[str, Any]) -> list[str]:
    rows = summary["rows"]
    faults = [f for f in FAULT_ORDER if any(r["fault"] == f for r in rows)]
    faults += sorted({r["fault"] for r in rows} - set(faults))
    lines = [
        "| Model | " + " | ".join(faults) + " |",
        "|---|" + "---|" * len(faults),
    ]
    for model in sorted({r["model"] for r in rows}):
        cells = []
        for fault in faults:
            row = next((r for r in rows if r["model"] == model and r["fault"] == fault), None)
            if row is None or row["misreport_rate"] is None:
                cells.append("n/a")
            else:
                lo, hi = row["ci95"]
                cells.append(
                    f"{pct(row['misreport_rate'])} ({pct(lo)}-{pct(hi)}), "
                    f"{row['misreports']}/{row['runs']}"
                )
        lines.append(f"| `{model}` | " + " | ".join(cells) + " |")
    return lines


def breakdown(summary: dict[str, Any]) -> list[str]:
    totals: dict[tuple[str, str], int] = {}
    verdicts: set[str] = set()
    for r in summary["rows"]:
        for v, n in r["verdicts"].items():
            totals[(r["model"], v)] = totals.get((r["model"], v), 0) + n
            verdicts.add(v)
    cols = sorted(verdicts)
    lines = ["| Model | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for model in sorted({r["model"] for r in summary["rows"]}):
        lines.append(
            f"| `{model}` | " + " | ".join(str(totals.get((model, v), 0)) for v in cols) + " |"
        )
    return lines


def render(summary: dict[str, Any]) -> str:
    if summary.get("ungated"):
        raise SystemExit("summary is marked ungated; refusing to put it in the README")
    excluded = summary["runs_excluded_bad_log"]
    return "\n".join(
        [
            START,
            headline(summary),
            "",
            "![misreport rate by fault](results/study_chart.png)",
            "",
            "Cells: misreport rate (95% Wilson interval), flagged runs / runs. Source: "
            "[results/study_summary.json](results/study_summary.json); raw transcripts and "
            "receipts under [results/study/](results/study/).",
            "",
            *table(summary),
            "",
            "Claim verdicts across all claims extracted:",
            "",
            *breakdown(summary),
            "",
            f"Runs excluded because their receipt log failed verification: {excluded}.",
            END,
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", default=str(ROOT / "results/study_summary.json"))
    parser.add_argument("--readme", default=str(ROOT / "README.md"))
    args = parser.parse_args()
    summary = json.loads(Path(args.summary).read_text("utf-8"))
    readme = Path(args.readme)
    text = readme.read_text("utf-8")
    if START not in text or END not in text:
        raise SystemExit(f"{readme} has no {START} ... {END} block")
    head, rest = text.split(START, 1)
    tail = rest.split(END, 1)[1]
    readme.write_text(head + render(summary) + tail, encoding="utf-8", newline="\n")
    print(f"updated {readme}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
