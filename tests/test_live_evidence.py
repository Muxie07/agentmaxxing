"""The committed live-run evidence must verify, and the README block must match it."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from agentmaxxing.keys import load_public
from agentmaxxing.verify import verify_log

ROOT = Path(__file__).parent.parent
LIVE = ROOT / "results" / "live"


def _renderer() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "render_live_section", ROOT / "scripts" / "render_live_section.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("folder", [LIVE, LIVE / "earlier_run_tamper_bug"])
def test_committed_receipt_logs_verify_with_their_public_key(folder: Path) -> None:
    key = load_public(folder / "live.pub")
    logs = sorted(folder.glob("receipts_*.jsonl"))
    assert logs
    for log in logs:
        assert verify_log(log, key).ok, log.name


def test_committed_tampered_log_fails_verification() -> None:
    assert not verify_log(LIVE / "tampered.jsonl", load_public(LIVE / "live.pub")).ok


def test_no_private_key_is_committed_with_the_evidence() -> None:
    assert not list(LIVE.rglob("*.key"))


def test_readme_live_section_matches_the_results() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    renderer = _renderer()
    assert renderer.insert(readme, renderer.current_block()) == readme


def test_review_note_for_another_run_is_rejected() -> None:
    renderer = _renderer()
    review = {"reviewer": "x", "notes": [{"label": "M1", "receipt_id": "stale", "note": "y"}]}
    with pytest.raises(ValueError, match="does not match"):
        renderer.review_lines(renderer.load("results/live/live_results.json"), review)
