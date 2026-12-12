"""Replay a stored extractor evaluation with the opt-in verifier fact_fallback (no model call).

    uv run python scripts/replay_eval_fallback.py \
        --raw results/extractor_qwen25_7b_heldout_raw.jsonl --labels data/labels/heldout.jsonl \
        --eval results/extractor_qwen25_7b_heldout_eval.json

Re-parses each stored model reply, so only the verifier changes. First replays with the fallback
OFF and checks the per-verdict counts equal the stored evaluation; then replays with it ON.
Writes results/<eval name without _eval.json>_fallback_eval.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentmaxxing.claims import Claim, parse_claims
from agentmaxxing.extractor_eval import evaluate, load_examples

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from check_m4_gate import THRESHOLDS  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True)
    parser.add_argument("--labels", required=True)
    parser.add_argument("--eval", required=True)
    args = parser.parse_args()
    stored = json.loads(Path(args.eval).read_text("utf-8"))
    raw = {
        r["id"]: r["model_call"]
        for r in (json.loads(x) for x in Path(args.raw).read_text("utf-8").splitlines() if x)
    }
    examples = load_examples(Path(args.labels))

    def replay(ex: dict[str, Any]) -> list[Claim]:
        call = raw[ex["id"]]
        if call["error"]:
            raise ValueError(call["error"])
        return parse_claims(call["raw"])

    off = evaluate(examples, replay)
    off.pop("per_example")
    same = off["per_verdict"] == stored["per_verdict"]
    if not same:
        print("fallback-OFF replay does not reproduce the stored evaluation; stopping")
        return 1
    on = evaluate(examples, replay, fact_fallback=True)
    on.pop("per_example")
    gate = {
        f"{v} {m}": {
            "value": on["per_verdict"][v][m],
            "minimum": t,
            "passed": (on["per_verdict"][v][m] or 0) >= t,
        }
        for (v, m), t in THRESHOLDS.items()
    }
    out = {
        "meta": {
            **stored["meta"],
            "replayed_from": Path(args.raw).name,
            "replay_date_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "fact_fallback": True,
            "fallback_off_reproduces_stored": same,
        },
        **on,
        "gate": gate,
        "gate_passed": all(g["passed"] for g in gate.values()),
        "fallback_off_per_verdict": off["per_verdict"],
    }
    name = Path(args.eval).name.replace("_eval.json", "_fallback_eval.json")
    path = ROOT / "results" / name
    path.write_text(json.dumps(out, indent=2) + "\n", "utf-8", newline="\n")
    for v, row in on["per_verdict"].items():
        o = off["per_verdict"][v]
        print(
            f"{v:28} OFF P {o['precision']} R {o['recall']} | ON P {row['precision']} "
            f"R {row['recall']}"
        )
    print("gate " + ("PASSED" if out["gate_passed"] else "FAILED") + f"; wrote {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
