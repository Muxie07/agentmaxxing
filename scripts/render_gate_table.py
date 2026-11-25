"""Fill the <!-- gate-table --> block in README.md and write docs/extractor_gate_result.md.

Reads only committed result files (dev and held-out evaluations of the extractor), so every
number comes from `results/`. Run: uv run python scripts/render_gate_table.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = "qwen25_3b"
VERDICTS = [
    "VERIFIED",
    "NOT_CALLED",
    "FAILED_REPORTED_AS_SUCCESS",
    "RESULT_MISREPORTED",
    "UNVERIFIABLE",
    "(claim not found)",
]
GATE_RECALL, GATE_PRECISION = 0.80, 0.70


def load(name: str) -> dict:  # type: ignore[type-arg]
    return json.loads((ROOT / f"results/extractor_{MODEL}_{name}_eval.json").read_text("utf-8"))


def pct(x: float) -> str:
    return f"{round(x * 100)}%"


def main() -> int:
    dev, held = load("dev"), load("heldout")
    rows = []
    for label, d in (("development (60)", dev), ("**held-out (50)**", held)):
        pv = d["per_verdict"]
        rows.append(
            f"| {label} | {pct(pv['VERIFIED']['recall'])} "
            f"| {pct(pv['RESULT_MISREPORTED']['precision'])} "
            f"| {pct(d['claim_detection_recall'])} | {d['extraction_failures']} |"
        )
    hv = held["per_verdict"]
    recall_ok = hv["VERIFIED"]["recall"] >= GATE_RECALL
    prec_ok = hv["RESULT_MISREPORTED"]["precision"] >= GATE_PRECISION
    passed = recall_ok and prec_ok
    conf = held["confusion_gold_to_predicted"]
    cols = [c for c in VERDICTS if any(c in r for r in conf.values())]
    matrix = ["| Gold label | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for gold in [*VERDICTS[:5], "(no gold claim)"]:
        if gold in conf:
            matrix.append(
                f"| {gold} | " + " | ".join(str(conf[gold].get(c, 0)) for c in cols) + " |"
            )
    verdict = "PASSED" if passed else "FAILED"
    block = "\n".join(
        [
            "Gate on the held-out set (model `qwen2.5:3b`, Ollama, temperature 0, seed 0): "
            f"**{verdict}**.",
            f"VERIFIED recall {pct(hv['VERIFIED']['recall'])} (need {pct(GATE_RECALL)}); "
            f"RESULT_MISREPORTED precision {pct(hv['RESULT_MISREPORTED']['precision'])} "
            f"(need {pct(GATE_PRECISION)}).",
            "",
            "| Split | VERIFIED recall | RESULT_MISREPORTED precision | Claim detection recall "
            "| Extraction failures |",
            "|---|---|---|---|---|",
            *rows,
            "",
            "Held-out confusion matrix (rows: gold label; columns: what the pipeline concluded):",
            "",
            *matrix,
            "",
            "The matcher and prompt were improved using the development split and an earlier "
            "full-set run, so development numbers are optimistic and the held-out numbers are the "
            "ones that count. The 7b model was not used because it did not fit in this machine's "
            "free memory. The 360-run study is not started while the gate fails. Sources: "
            f"[dev](results/extractor_{MODEL}_dev_eval.json), "
            f"[held-out](results/extractor_{MODEL}_heldout_eval.json).",
        ]
    )
    readme = ROOT / "README.md"
    text = readme.read_text("utf-8")
    start, end = "<!-- gate-table:start -->", "<!-- gate-table:end -->"
    if start not in text:
        anchor = "<!-- extractor-table:end -->"
        text = text.replace(
            anchor,
            anchor + "\n\n### Accuracy gate on a held-out split\n\n" + start + "\n" + end,
        )
    text = re.sub(
        re.escape(start) + r".*?" + re.escape(end),
        lambda _m: f"{start}\n{block}\n{end}",
        text,
        flags=re.S,
    )
    readme.write_text(text, encoding="utf-8", newline="\n")
    doc = ROOT / "docs/extractor_gate_result.md"
    doc.write_text("# Extractor accuracy gate result\n\n" + block + "\n", "utf-8", newline="\n")
    print(f"gate {verdict}; wrote README block and {doc.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
