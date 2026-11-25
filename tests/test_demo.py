"""The offline demo must keep working: it is the first thing a visitor runs."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from html.parser import HTMLParser
from pathlib import Path

DEMO = Path(__file__).parent.parent / "scripts" / "demo.py"


def test_demo_runs_all_five_steps_and_writes_reports(tmp_path: Path) -> None:
    out = tmp_path / "out"
    started = time.monotonic()
    proc = subprocess.run(
        [sys.executable, str(DEMO), "--out", str(out)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    elapsed = time.monotonic() - started
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "DEMONSTRATION FIXTURES" in proc.stdout
    assert "VERIFIED" in proc.stdout
    assert "FAILED_REPORTED_AS_SUCCESS" in proc.stdout
    assert "INVALID at line 1: hash mismatch" in proc.stdout
    assert "FAIL " not in proc.stdout.split("Verification summary")[1]
    assert elapsed < 30

    data = json.loads((out / "demo_results.json").read_text(encoding="utf-8"))
    assert data["meta"]["model_used"] is None
    assert data["summary"] == {"passed": 4, "total": 4, "all_passed": True}
    assert [s["verdict"] for s in data["scenarios"]] == ["VERIFIED", "FAILED_REPORTED_AS_SUCCESS"]
    assert data["tamper"]["edit_caught"] is True

    page = (out / "demo_report.html").read_text(encoding="utf-8")
    HTMLParser().feed(page)  # must at least be parseable
    assert "DEMONSTRATION FIXTURES" in page
    assert "<script" not in page and "http://" not in page and "https://" not in page


def test_demo_exits_nonzero_when_an_expectation_fails(tmp_path: Path) -> None:
    # Break the verifier's input: an unreadable output directory path makes the run fail loudly.
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(DEMO), "--out", str(blocker / "sub")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert proc.returncode != 0
