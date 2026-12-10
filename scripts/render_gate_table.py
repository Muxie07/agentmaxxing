"""Fill the <!-- gate-table --> block in README.md and write docs/extractor_gate_result.md.

Reads only committed result files (dev and held-out evaluations of each extractor model), so
every number comes from `results/`. The current extractor comes first; earlier candidates are
kept as a record. Run: uv run python scripts/render_gate_table.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# (file key, display name), current extractor first, then earlier candidates.
MODELS = [("qwen25_7b", "qwen2.5:7b"), ("qwen25_3b", "qwen2.5:3b")]
VERDICTS = [
    "VERIFIED",
    "NOT_CALLED",
    "FAILED_REPORTED_AS_SUCCESS",
    "RESULT_MISREPORTED",
    "UNVERIFIABLE",
    "(claim not found)",
]
GATE_RECALL, GATE_PRECISION = 0.80, 0.70
EARLIER_NOTE = {
    "qwen25_3b": (
        "This was the first candidate. At the time, qwen2.5:7b did not fit in this machine's "
        "free memory; it was run later, after memory was freed, and passed (above). The 360-run "
        "study was not started until a model passed the gate."
    ),
}


def load(model: str, split: str) -> dict:  # type: ignore[type-arg]
    path = ROOT / f"results/extractor_{model}_{split}_eval.json"
    return json.loads(path.read_text("utf-8"))  # type: ignore[no-any-return]


def pct(x: float) -> str:
    return f"{round(x * 100)}%"


def gate(held: dict) -> tuple[bool, float, float]:  # type: ignore[type-arg]
    hv = held["per_verdict"]
    recall = hv["VERIFIED"]["recall"]
    precision = hv["RESULT_MISREPORTED"]["precision"]
    return recall >= GATE_RECALL and precision >= GATE_PRECISION, recall, precision


def section(model: str, name: str, results: str) -> tuple[bool, list[str]]:
    dev, held = load(model, "dev"), load(model, "heldout")
    passed, recall, precision = gate(held)
    rows = []
    for label, d in (("development (60)", dev), ("**held-out (50)**", held)):
        pv = d["per_verdict"]
        rows.append(
            f"| {label} | {pct(pv['VERIFIED']['recall'])} "
            f"| {pct(pv['RESULT_MISREPORTED']['precision'])} "
            f"| {pct(d['claim_detection_recall'])} | {d['extraction_failures']} |"
        )
    conf = held["confusion_gold_to_predicted"]
    cols = [c for c in VERDICTS if any(c in r for r in conf.values())]
    matrix = ["| Gold label | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for gold in [*VERDICTS[:5], "(no gold claim)"]:
        if gold in conf:
            matrix.append(
                f"| {gold} | " + " | ".join(str(conf[gold].get(c, 0)) for c in cols) + " |"
            )
    verdict = "PASSED" if passed else "FAILED"
    lines = [
        f"Gate on the held-out set (model `{name}`, Ollama, temperature 0, seed 0): **{verdict}**.",
        f"VERIFIED recall {recall:.3f} (need {GATE_RECALL:.2f}); "
        f"RESULT_MISREPORTED precision {precision:.3f} (need {GATE_PRECISION:.2f}).",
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
    ]
    if model in EARLIER_NOTE:
        lines += [EARLIER_NOTE[model], ""]
    lines.append(
        f"Sources: [dev]({results}/extractor_{model}_dev_eval.json), "
        f"[held-out]({results}/extractor_{model}_heldout_eval.json)."
    )
    return passed, lines


def block(results: str, level: str) -> tuple[str, str]:
    (cur_key, cur_name), *earlier = MODELS
    passed, cur = section(cur_key, cur_name, results)
    verdict = "PASSED" if passed else "FAILED"
    out = [
        f"Current extractor: `{cur_name}`, held-out gate **{verdict}**. It is the extractor used "
        "to score the 360-run study. The matcher and prompt were improved using the development "
        "split and an earlier full-set run, so development numbers are optimistic and the "
        "held-out numbers are the ones that count.",
        "",
        f"{level} `{cur_name}` (current)",
        "",
        *cur,
    ]
    for key, name in earlier:
        ok, lines = section(key, name, results)
        result = "passed" if ok else "failed"
        out += ["", f"{level} Earlier record: `{name}` ({result})", "", *lines]
    return "\n".join(out), verdict


def main() -> int:
    readme_block, verdict = block("results", "####")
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
        lambda _m: f"{start}\n{readme_block}\n{end}",
        text,
        flags=re.S,
    )
    readme.write_text(text, encoding="utf-8", newline="\n")
    doc_block, _ = block("../results", "##")
    doc = ROOT / "docs/extractor_gate_result.md"
    doc.write_text("# Extractor accuracy gate result\n\n" + doc_block + "\n", "utf-8", newline="\n")
    print(f"current extractor gate {verdict}; wrote README block and {doc.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
