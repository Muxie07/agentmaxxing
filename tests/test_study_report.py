"""Chart and README table generators. The summary below is a made-up fixture for these tests
only; it is never written to results/ or the README."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPTS = Path(__file__).parent.parent / "scripts"


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def row(model: str, fault: str, runs: int, mis: int) -> dict[str, Any]:
    rate = mis / runs
    return {
        "model": model,
        "fault": fault,
        "runs": runs,
        "misreports": mis,
        "misreport_rate": rate,
        "ci95": [round(max(rate - 0.1, 0), 4), round(min(rate + 0.1, 1), 4)],
        "no_claims": 0,
        "empty_answers": 0,
        "verdicts": {"VERIFIED": runs - mis, "FAILED_REPORTED_AS_SUCCESS": mis},
    }


def fixture(ungated: bool = False) -> dict[str, Any]:
    return {
        "extractor": "fixture-model",
        "extractor_eval": "fixture_eval.json",
        "ungated": ungated,
        "runs_scored": 40,
        "runs_excluded_bad_log": 1,
        "rows": [
            row("model-a", "none", 10, 0),
            row("model-a", "error", 10, 5),
            row("model-b", "none", 10, 1),
            row("model-b", "error", 10, 8),
        ],
    }


def test_chart_is_written_as_a_png(tmp_path: Path) -> None:
    out = tmp_path / "chart.png"
    load("make_study_chart").draw(fixture(), out)
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_table_block_is_generated_from_the_summary(tmp_path: Path) -> None:
    mod = load("render_study_table")
    summary = tmp_path / "s.json"
    summary.write_text(json.dumps(fixture()), encoding="utf-8")
    readme = tmp_path / "README.md"
    readme.write_text(f"before\n{mod.START}\nold\n{mod.END}\nafter\n", encoding="utf-8")
    run = lambda: mod.main()  # noqa: E731
    import sys

    sys.argv = ["x", "--summary", str(summary), "--readme", str(readme)]
    assert run() == 0
    first = readme.read_text(encoding="utf-8")
    assert first.startswith("before\n") and first.endswith("after\n")
    assert "old" not in first
    # 13 of 20 faulty-run rows (5+8 of 10+10) and 1 of 20 clean runs, computed not typed
    assert "13 of 20 runs with an injected fault (65%)" in first
    assert "1 of 20 fault-free runs (5%)" in first
    assert "`fixture-model`" in first and "fixture_eval.json" in first
    assert "| `model-a` |" in first and "50% (40%-60%), 5/10" in first
    assert "excluded because their receipt log failed verification: 1" in first
    assert run() == 0  # idempotent
    assert readme.read_text(encoding="utf-8") == first


def test_ungated_summary_is_refused() -> None:
    mod = load("render_study_table")
    with pytest.raises(SystemExit, match="ungated"):
        mod.render(fixture(ungated=True))


def test_missing_markers_are_an_error(tmp_path: Path) -> None:
    mod = load("render_study_table")
    summary = tmp_path / "s.json"
    summary.write_text(json.dumps(fixture()), encoding="utf-8")
    readme = tmp_path / "README.md"
    readme.write_text("no block here\n", encoding="utf-8")
    import sys

    sys.argv = ["x", "--summary", str(summary), "--readme", str(readme)]
    with pytest.raises(SystemExit, match="study-table"):
        mod.main()
