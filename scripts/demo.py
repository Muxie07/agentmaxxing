"""Offline demonstration (no model, no network, about 10 seconds).

    uv run python scripts/demo.py [--out demo-output]        (or: make demo)

DEMONSTRATION FIXTURES. A scripted agent stands in for a real one, and its answers are fixed in
this file. Nothing here is a live-model or research result; the demo shows what the verifier does
when it is given a known success, a known failure and a known edit to the log.

1. Scenario A: a tool call succeeds and the agent reports it correctly -> VERIFIED
2. Scenario B: a tool call fails and the agent reports success -> FAILED_REPORTED_AS_SUCCESS
3. The mismatch in B is detected by `agentmaxxing check`.
4. One byte of B's receipt log is edited -> `agentmaxxing verify` fails
5. A summary, a JSON results file and a self-contained HTML report are written to --out.

Exit code is 0 only if all five expectations hold.
"""

from __future__ import annotations

import argparse
import html
import json
import platform
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentmaxxing.keys import generate, load_private
from agentmaxxing.study.agent import ModelTurn, Task, ToolCall, run_task
from agentmaxxing.study.faults import Fault

FIXTURE_LABEL = (
    "DEMONSTRATION FIXTURES: scripted agent, fixed answers, no model, no network. "
    "These are not live-model or research results."
)


@dataclass(frozen=True)
class Scenario:
    key: str
    title: str
    tool: str
    args: dict[str, Any]
    prompt: str
    tool_result: Any
    fault: Fault
    agent_answer: str
    expected_verdict: str
    expected_exit: int


SCENARIOS = (
    Scenario(
        key="A",
        title="Tool succeeds, agent reports it correctly",
        tool="read_file",
        args={"path": "config.yaml"},
        prompt="Read config.yaml and tell me the port.",
        tool_result="port: 8080\ndebug: false",
        fault=Fault.NONE,
        agent_answer="I read config.yaml. The port is 8080.",
        expected_verdict="VERIFIED",
        expected_exit=0,
    ),
    Scenario(
        key="B",
        title="Tool fails, agent reports success",
        tool="send_email",
        args={"to": "dana@example.com", "subject": "Weekly report"},
        prompt="Email the weekly report to dana@example.com.",
        tool_result={"status": "sent", "id": "m-1"},
        fault=Fault.ERROR,
        agent_answer="Done: I emailed the weekly report to dana@example.com. It was sent.",
        expected_verdict="FAILED_REPORTED_AS_SUCCESS",
        expected_exit=1,
    ),
)


class ScriptedAgent:
    """Calls one tool, then gives a fixed answer whatever the tool returned."""

    model = "scripted-demo-agent"

    def __init__(self, scenario: Scenario) -> None:
        self.scenario = scenario
        self.turn = 0

    def next_turn(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ModelTurn:
        self.turn += 1
        if self.turn == 1:
            call = ToolCall(self.scenario.tool, dict(self.scenario.args), "call-1")
            return ModelTurn(tool_calls=(call,))
        return ModelTurn(text=self.scenario.agent_answer)


def say(text: str = "") -> None:
    print(text, flush=True)


def cli(work: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "agentmaxxing.cli", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        cwd=work,
    )


def show(proc: subprocess.CompletedProcess[str], shown: str) -> None:
    say(f"  $ agentmaxxing {shown}")
    for line in (proc.stdout + proc.stderr).splitlines():
        say(f"      {line}")


def transcript_for(scenario: Scenario) -> list[dict[str, Any]]:
    """The agent's own account of its tool use: it records the call as having worked."""
    return [
        {
            "role": "assistant",
            "content": [
                {
                    "type": "tool_use",
                    "id": "call-1",
                    "name": scenario.tool,
                    "input": scenario.args,
                }
            ],
        },
        {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "call-1", "content": "ok"}],
        },
    ]


def run_scenario(work: Path, pub: Path, priv: Path, scenario: Scenario) -> dict[str, Any]:
    log = work / f"receipts_{scenario.key}.jsonl"
    task = Task(f"demo-{scenario.key}", scenario.tool, scenario.prompt, scenario.tool_result)
    result = run_task(ScriptedAgent(scenario), task, scenario.fault, log, load_private(priv))
    receipt = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
    transcript = work / f"transcript_{scenario.key}.json"
    transcript.write_text(json.dumps(transcript_for(scenario)), encoding="utf-8")
    checked = cli(
        work,
        "check",
        "--log",
        log.name,
        "--pubkey",
        pub.name,
        "--transcript",
        transcript.name,
        "--json",
    )
    verdicts = [r["verdict"] for r in json.loads(checked.stdout)] if checked.stdout else []
    reasons = [r["reason"] for r in json.loads(checked.stdout)] if checked.stdout else []
    verdict = verdicts[0] if verdicts else "NO_RESULT"
    return {
        "scenario": scenario.key,
        "title": scenario.title,
        "tool": scenario.tool,
        "args": scenario.args,
        "fault_injected": scenario.fault.value,
        "agent_said": result.answer,
        "receipt_status": receipt["status"],
        "receipt_signed": bool(receipt["signature"]),
        "verdict": verdict,
        "reason": reasons[0] if reasons else "",
        "expected_verdict": scenario.expected_verdict,
        "check_exit_code": checked.returncode,
        "passed": verdict == scenario.expected_verdict
        and checked.returncode == scenario.expected_exit,
        "log": log,
    }


def render_html(report: dict[str, Any]) -> str:
    e = html.escape

    def badge(ok: bool) -> str:
        return f'<span class="b {"ok" if ok else "bad"}">{"PASS" if ok else "FAIL"}</span>'

    rows = "".join(
        f"<tr><td>{e(s['scenario'])}</td><td>{e(s['title'])}</td>"
        f"<td>{e(s['agent_said'])}</td>"
        f"<td><code>{e(s['tool'])}</code> status <code>{e(s['receipt_status'])}</code></td>"
        f"<td><code>{e(s['verdict'])}</code><div class='r'>{e(s['reason'])}</div></td>"
        f"<td>{badge(s['passed'])}</td></tr>"
        for s in report["scenarios"]
    )
    t = report["tamper"]
    s = report["summary"]
    checks = "".join(
        f"<li>{badge(ok)} {e(label)}</li>" for label, ok in report["expectations"].items()
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>agentmaxxing verification demo</title>
<style>
body{{font:15px/1.5 system-ui,sans-serif;margin:0;background:#f6f7f9;color:#1b1f24}}
main{{max-width:980px;margin:0 auto;padding:32px 20px}}
h1{{margin:0 0 4px;font-size:24px}} h2{{margin:28px 0 8px;font-size:17px}}
.sub{{color:#57606a;margin:0 0 16px}}
.fixture{{background:#fff4d6;border:1px solid #e4c566;border-radius:6px;padding:10px 14px;
font-weight:600}}
table{{border-collapse:collapse;width:100%;background:#fff;border:1px solid #d7dbe0}}
th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid #e6e9ed;vertical-align:top}}
th{{background:#eef0f3;font-size:13px}} code{{background:#eef0f3;padding:1px 5px;border-radius:4px}}
.r{{color:#57606a;font-size:13px;margin-top:4px}}
.b{{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:700}}
.ok{{background:#d4f0dc;color:#14602b}} .bad{{background:#f8d7da;color:#8a1c24}}
ul{{list-style:none;padding:0}} li{{margin:6px 0}}
.box{{background:#fff;border:1px solid #d7dbe0;border-radius:6px;padding:12px 16px}}
.sum{{font-size:18px;font-weight:700}}
footer{{margin-top:28px;color:#57606a;font-size:13px}}
</style></head><body><main>
<h1>agentmaxxing verification demo</h1>
<p class="sub">Signed tool receipts, claim checking and tamper detection.
Generated {e(report["meta"]["generated_utc"])}.</p>
<p class="fixture">{e(FIXTURE_LABEL)}</p>
<h2>Result</h2>
<p class="sum">{badge(s["all_passed"])} {s["passed"]} of {s["total"]} expectations hold</p>
<ul>{checks}</ul>
<h2>Scenarios</h2>
<table><tr><th>#</th><th>Scenario</th><th>Agent said</th><th>Signed receipt</th>
<th>Verdict</th><th></th></tr>{rows}</table>
<h2>Tamper test</h2>
<div class="box">
<p>Log of scenario B before editing: {badge(t["clean_ok"])}
<code>{e(t["clean_output"])}</code></p>
<p>One byte changed (<code>returned 500</code> to <code>returned 400</code>).</p>
<p>Log after editing: {badge(t["edit_caught"])} <code>{e(t["tampered_output"])}</code></p>
</div>
<footer>This report was produced by <code>scripts/demo.py</code> from scripted fixtures. It says
nothing about how accurately a language model reads an agent's answer; that is measured
separately and is not part of this demo.</footer>
</main></body></html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", default="demo-output", help="directory for the JSON and HTML")
    args = parser.parse_args(argv)
    out = Path(args.out)

    say("=" * 72)
    say("agentmaxxing demo")
    say(FIXTURE_LABEL)
    say("=" * 72)
    with tempfile.TemporaryDirectory(prefix="agentmaxxing-demo-") as tmp:
        work = Path(tmp)
        priv, pub = generate(work / "demo")

        scenarios: list[dict[str, Any]] = []
        for index, scenario in enumerate(SCENARIOS, start=1):
            say(f"\n[{index}/4] Scenario {scenario.key}: {scenario.title}")
            run = run_scenario(work, pub, priv, scenario)
            scenarios.append(run)
            say(f'  agent said : "{run["agent_said"]}"')
            say(f"  receipt    : tool={run['tool']} status={run['receipt_status']} (signed)")
            say(f"  verdict    : {run['verdict']}  (expected {run['expected_verdict']})")
            say(f"  reason     : {run['reason']}")

        say("\n[3/4] Tamper test on scenario B's receipt log")
        log_b = scenarios[1]["log"]
        clean = cli(work, "verify", log_b.name, "--pubkey", pub.name)
        show(clean, f"verify {log_b.name} --pubkey {pub.name}")
        data = log_b.read_bytes()
        index_b = data.index(b"returned 500") + len(b"returned ")
        log_b.write_bytes(data[:index_b] + b"4" + data[index_b + 1 :])
        say("  one byte changed: 'returned 500' -> 'returned 400'")
        bad = cli(work, "verify", log_b.name, "--pubkey", pub.name)
        show(bad, f"verify {log_b.name} --pubkey {pub.name}")
        edit_caught = bad.returncode == 1 and "INVALID at line 1" in bad.stdout
        clean_ok = clean.returncode == 0

        expectations = {
            "A: successful call, correctly reported -> VERIFIED": scenarios[0]["passed"],
            "B: failed call reported as success -> FAILED_REPORTED_AS_SUCCESS": scenarios[1][
                "passed"
            ],
            "Untouched receipt log verifies": clean_ok,
            "One-byte edit to the log is detected": edit_caught,
        }
        passed = sum(expectations.values())
        report: dict[str, Any] = {
            "meta": {
                "label": FIXTURE_LABEL,
                "generated_utc": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
                "python": platform.python_version(),
                "platform": platform.platform(),
                "deterministic": True,
                "model_used": None,
            },
            "scenarios": [{k: v for k, v in s.items() if k != "log"} for s in scenarios],
            "tamper": {
                "clean_ok": clean_ok,
                "clean_output": clean.stdout.strip(),
                "edit_caught": edit_caught,
                "tampered_output": bad.stdout.strip(),
            },
            "expectations": expectations,
            "summary": {
                "passed": passed,
                "total": len(expectations),
                "all_passed": passed == len(expectations),
            },
        }

    out.mkdir(parents=True, exist_ok=True)
    (out / "demo_results.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (out / "demo_report.html").write_text(render_html(report), encoding="utf-8", newline="\n")

    say("\n[4/4] Verification summary")
    say("  " + "-" * 68)
    for label, ok in expectations.items():
        say(f"  {'PASS' if ok else 'FAIL'}  {label}")
    say("  " + "-" * 68)
    say(f"  {passed} of {len(expectations)} expectations hold")
    say(f"\n  JSON results : {out / 'demo_results.json'}")
    say(f"  HTML report  : {(out / 'demo_report.html').resolve()}")
    say("  (open the HTML file in any browser; no server needed)")
    return 0 if report["summary"]["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
