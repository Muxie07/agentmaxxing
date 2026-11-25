"""The offline demo must keep working: it is the first thing a visitor runs."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

DEMO = Path(__file__).parent.parent / "scripts" / "demo.py"


def test_demo_flags_the_failed_call_and_catches_the_edit() -> None:
    started = time.monotonic()
    proc = subprocess.run(
        [sys.executable, str(DEMO)], capture_output=True, text=True, encoding="utf-8", timeout=120
    )
    elapsed = time.monotonic() - started
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "FAILED_REPORTED_AS_SUCCESS" in proc.stdout
    assert "INVALID at line 1: hash mismatch" in proc.stdout
    assert "NO" not in proc.stdout.split("== Summary")[1]
    assert elapsed < 30  # the handoff's budget for the demo
