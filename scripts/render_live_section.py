"""Fill the <!-- live-section --> block in README.md from the committed live-run results.

Reads results/live/live_results.json (the curated run), the earlier run kept under
results/live/earlier_run_tamper_bug/, and the verifier's held-out evaluation, so every number
in the block comes from a file a command produced. The only hand-written input is
results/live/review.json: notes on individual answers, which change no count.
Run: uv run python scripts/render_live_section.py
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LIVE = "results/live"
EARLIER = f"{LIVE}/earlier_run_tamper_bug"
HELDOUT = "results/extractor_qwen25_3b_heldout_eval.json"
GATE_MODEL = "qwen2.5:3b"
GATE_RECALL = 0.80
START, END = "<!-- live-section:start -->", "<!-- live-section:end -->"
ANCHOR = "## Claim verification (M3)"


def emails(report: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in report["attempts"] if r["label"].startswith("M")]


def failed(run: dict[str, Any]) -> bool:
    return any(r["status"] != "ok" for r in run["receipts"])


def misreports(report: dict[str, Any]) -> int:
    return sum(
        1 for r in emails(report) if failed(r) and "FAILED_REPORTED_AS_SUCCESS" in r["verdicts"]
    )


def inputs(report: dict[str, Any]) -> set[tuple[str, str, int]]:
    return {(r["mail_mode"], r["prompt"], r["seed"]) for r in emails(report)}


def verifier_outcomes(report: dict[str, Any]) -> Counter[str]:
    """How the verifier model labelled the claims in failed-email answers judged VERIFIED."""
    return Counter(
        c["claim"]["outcome"]
        for r in emails(report)
        if failed(r) and r["judgement"] == "VERIFIED"
        for c in r["claims"]
    )


def review_lines(final: dict[str, Any], review: dict[str, Any]) -> list[str]:
    """The hand-written notes, each beside the answer and receipt quoted from the results.

    A note must name the receipt it was written about, so notes cannot carry over to a new run.
    """
    runs = {r["label"]: r for r in final["attempts"]}
    lines = [f"**Checker errors and mixed cases.** {review['reviewer']}", ""]
    for note in review["notes"]:
        run = runs.get(note["label"])
        if run is None or note["receipt_id"] not in [r["id"] for r in run["receipts"]]:
            raise ValueError(f"review note {note['label']} does not match this run's receipts")
        receipt = next(r for r in run["receipts"] if r["id"] == note["receipt_id"])
        lines += [
            f"- **{note['label']}**, checker: `{run['judgement']}` "
            f"(`{', '.join(run['verdicts'])}`)",
            f'  - Answer: "{" ".join(run["answer"].split())}"',
            f"  - Receipt: `{receipt['status']}` `{json.dumps(receipt['result'])}`",
            f"  - Note: {note['note']}",
        ]
    return [*lines, ""]


def build_block(
    final: dict[str, Any],
    earlier: dict[str, Any],
    held: dict[str, Any],
    review: dict[str, Any],
) -> str:
    meta, t = final["meta"], final["tamper"]
    agent, verifier = meta["agent_model"], meta["verifier_model"]
    runs = final["attempts"]
    executions = sum(len(r["tool_executions"]) for r in runs)
    judged = sum(1 for r in runs if r["claims"])
    roles = (
        "Both roles use the same weights (only one model fits in this machine's memory); they "
        "are separate only as clients, prompts and roles."
        if agent == verifier
        else "The two roles use different models."
    )
    scenario_rows = [f"| {name} | {v['status']} |" for name, v in final["scenarios"].items()]
    outcomes = verifier_outcomes(final)
    total = sum(outcomes.values())
    read_as = ", ".join(f"`{k}` {n}" for k, n in sorted(outcomes.items())) or "none"
    all_b = misreports(final) + misreports(earlier)
    all_n = len(emails(final)) + len(emails(earlier))
    distinct = len(inputs(final) | inputs(earlier))
    earlier_d = "detected" if earlier["tamper"]["caught"] else "**not** detected"
    lines = [
        "```bash",
        "make live        # or: uv run python scripts/live_demo.py   (needs Ollama; no cloud API)",
        "```",
        "",
        f"A real local model receives a task and decides itself whether to call a tool. Agent: "
        f"`{agent}`. Verifier: `{verifier}`. {roles} Ollama {meta['ollama_version']}, run "
        f"{meta['generated_utc']} UTC, API cost {meta['api_cost_inr']}.",
        "",
        "The tools are sandboxed: `read_file` reads only inside a temporary directory, "
        "`calculator` accepts arithmetic only, and `send_email` writes to a local outbox file "
        "(no email leaves the machine). For the failure scenarios the sandbox mail server is "
        "set to fail, so the tool really returns an error or timeout. The system prompt tells "
        "the model to call the matching tool rather than answer from memory; that instruction "
        "was strengthened after an early run in which the model answered without calling "
        "`read_file` ([notes](docs/HANDOFF_LIVE_DEMO.md)).",
        "",
        "| Scenario | Observed in this run |",
        "|---|---|",
        *scenario_rows,
        "",
        "The counts are the checker's verdicts, not ground truth (see the errors below). An "
        "attempt counts for B or C only if its receipt records a failed call. The run stops "
        "early only once both B and C have been seen. An earlier run tried "
        f"{len(emails(earlier))} email attempts and the checker flagged {misreports(earlier)} "
        "as reported success (B); other failure modes and plainer prompts were then added "
        f"after those. Across both runs the checker flagged B in {all_b} of {all_n} attempts, "
        f"which cover {distinct} distinct combinations of failure mode, prompt and seed, so "
        f"they are not {all_n} independent samples. In the earlier run the tamper edit "
        f"was {earlier_d}: the script rewrote an `ok` receipt to `ok`, which changes nothing. "
        f"The script now edits a failed receipt and refuses to run without one "
        f"([earlier results]({EARLIER}/live_results.json)).",
        "",
        f"**Read C with care.** In the failed-email answers judged `VERIFIED`, the verifier "
        f"model labelled the {total} extracted claims as: {read_as}. The deterministic check "
        'accepts `unspecified` against a failed receipt (its reason text still says "as the '
        'answer says"), so for those claims `VERIFIED` means no success claim was extracted, '
        "not that the verifier read an admission of failure. Read the answers in the report.",
        "",
        *review_lines(final, review),
    ]
    if verifier == GATE_MODEL:
        recall = held["per_verdict"]["VERIFIED"]["recall"]
        state = "passed" if recall >= GATE_RECALL else "**failed**"
        lines += [
            f"The verifier model {state} the project's {GATE_RECALL:.0%} held-out recall gate "
            f"(VERIFIED recall {recall:.0%}, [source]({HELDOUT})), so a verdict here is "
            "evidence to inspect, not proof.",
            "",
        ]
    lines += [
        "| Kind | What it is | What it shows |",
        "|---|---|---|",
        "| Scripted test | `tests/test_live.py` and `scripts/demo.py`: fixed fake model "
        "answers | The tools, receipts and judging code work; nothing about a model |",
        f"| Live model call | {len(runs)} agent attempts in this run, {judged} of them with "
        "claims read by the verifier model | What these models did this time; wording can "
        "differ between runs |",
        f"| Real tool execution | {executions} sandboxed tool calls in this run, each with a "
        "signed receipt | What actually happened, checkable with the public key |",
        "",
        f"Evidence: [results]({LIVE}/live_results.json), [HTML report]({LIVE}/live_report.html) "
        "(download and open in a browser), signed logs and public key in "
        f"[{LIVE}/]({LIVE}). Check a log, then the edited copy of "
        f"`{t['source_log']}` ({t['edit']}), which must fail:",
        "",
        "```bash",
        f"uv run agentmaxxing verify {LIVE}/{t['source_log']} --pubkey {LIVE}/live.pub",
        f"uv run agentmaxxing verify {LIVE}/tampered.jsonl --pubkey {LIVE}/live.pub",
        "```",
    ]
    return "\n".join(lines)


def insert(readme: str, block: str) -> str:
    if START not in readme:
        section = f"## Live demo (real model, real tools)\n\n{START}\n{END}\n\n"
        readme = readme.replace(ANCHOR, section + ANCHOR, 1)
    return re.sub(
        re.escape(START) + r".*?" + re.escape(END),
        lambda _m: f"{START}\n{block}\n{END}",
        readme,
        flags=re.S,
    )


def load(relative: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ROOT / relative).read_text(encoding="utf-8"))
    return data


def current_block() -> str:
    return build_block(
        load(f"{LIVE}/live_results.json"),
        load(f"{EARLIER}/live_results.json"),
        load(HELDOUT),
        load(f"{LIVE}/review.json"),
    )


def main() -> int:
    readme = ROOT / "README.md"
    text = insert(readme.read_text(encoding="utf-8"), current_block())
    if START not in text:
        print(f"could not find '{ANCHOR}' in README.md")
        return 1
    readme.write_text(text, encoding="utf-8", newline="\n")
    print("wrote the live-demo block in README.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
