# Progress

Handback reports are appended below, one per milestone.

## M0 Scaffold

```
MILESTONE: M0 Scaffold
STATUS: done
COMMIT: 5155964 M0: scaffold (uv project, CLI entry point, CI, Makefile, license, README skeleton)
TESTS: 2/2, `uv run pytest tests/test_cli_help.py`, coverage not measured
CI: not run (workflow written, nothing pushed)
EVIDENCE: pyproject.toml, Makefile, .github/workflows/ci.yml, LICENSE, README.md, src/agentmaxxing/, tests/test_cli_help.py, uv.lock
NUMBERS: none claimed
DEVIATIONS: HANDOFF.md and CLAUDE.md are committed with M0 so the spec travels with the repo. `make demo` and `make study` exist but exit 1 with "not implemented" until M5/M4. uv was not installed; installed via `pip install uv` into Python 3.12.
KNOWN GAPS: CI has never run. `make` is not installed on this Windows machine, so the Makefile targets were not executed; the equivalent `uv run` commands were.
NEEDS MUFEED: push when ready, then confirm CI is green on GitHub.
```

## M1 Receipts

```
MILESTONE: M1 Receipts
STATUS: done
COMMIT: 8d67d15 M1: signed, hash-chained receipts, keygen and verify with tamper-detection tests
TESTS: 24/24, `uv run pytest --cov=agentmaxxing`, 93% line coverage (254 statements, 19 missed)
CI: not run (nothing pushed)
EVIDENCE: src/agentmaxxing/{receipts,store,keys,verify,cli}.py, tests/test_receipts.py, docs/receipts.md, .gitattributes
NUMBERS: 24 tests and 93% coverage, both from the pytest run above (not stored under results/; reproduce with the command). ruff check/format and `mypy --strict` on src: clean.
DEVIATIONS: Added `--expect-head` to `verify` (not in the spec) because removal of whole receipts from the end of a log is otherwise undetectable. Added .gitattributes (eol=lf) so the Makefile and workflow keep LF endings on Windows. Receipt stores redacted args/result plus SHA-256 over the raw values.
KNOWN GAPS: Tail removal is only caught if the caller pins the head hash. The private-key holder can forge a whole log. Redaction matches key names only, not secrets inside free text. Single-process writer only (no cross-process file lock). Uncovered lines are mostly defensive schema-error branches in verify.py and store.py.
NEEDS MUFEED: push when ready and confirm CI is green. Say "continue" for M2.
```

## M2 MCP stdio proxy

```
MILESTONE: M2 MCP stdio proxy
STATUS: partial (code and automated tests done; the manual Claude Desktop run is Mufeed's and has not happened)
COMMIT: see `git log -1` (commit message: "M2: MCP stdio proxy with per-call receipts and integration tests")
TESTS: 36/36, `uv run pytest` (12 new in tests/test_proxy.py, 24 from M0/M1). Coverage not reported: the proxy runs in a subprocess, which pytest-cov does not measure here. Full suite run 4 times, no flakes seen. ruff check, ruff format --check, `mypy --strict` on src: clean.
CI: not run (nothing pushed)
EVIDENCE: src/agentmaxxing/proxy.py, src/agentmaxxing/cli.py (proxy command), tests/test_proxy.py, tests/support/{mock_server,raw_upstream}.py, docs/claude-desktop.md
NUMBERS: 36 tests (pytest run above); 3,000,000-character payload used in the large-payload test; no results/ files, no measured claims in the README.
DEVIATIONS: (1) Installed mcp resolved to 2.3.0, where FastMCP is now `mcp.server.mcpserver.MCPServer`; the mock server uses that. (2) Large payloads are forwarded whole, but the stored copy in the log is replaced by a marker above `--max-stored-bytes` (default 262144); result_sha256 stays exact. This changed receipts.py and store.py (new optional argument, M1 behaviour unchanged by default). (3) When the upstream exits non-zero on its own, open calls are recorded as `error` even if the client had also hung up. (4) When the SDK server loses stdin mid-call it replies with a JSON-RPC "Connection closed" error; that is recorded as `error`, because it is what the upstream said.
KNOWN GAPS: Not tested against a real Claude Desktop or a non-Python upstream. Only the `tools/call` + `notifications/cancelled` flow is tracked; a response with a null id is ignored. JSON-RPC batches are observed but the tests do not exercise them. Reused in-flight ids are handled in code but untested. A call the client never cancels and the upstream never answers (while both stay alive) stays open and gets no receipt until shutdown. Receipts are written when a call completes, so receipt order is completion order, not request order.
NEEDS MUFEED: Manual run, exact steps in docs/claude-desktop.md: (1) `uv run agentmaxxing keygen --out <dir>\agent`; (2) wrap one MCP server in %APPDATA%\Claude\claude_desktop_config.json as shown there; (3) fully restart Claude Desktop; (4) ask it to use a tool of that server; (5) run `uv run agentmaxxing verify <log> --pubkey <dir>\agent.pub` and expect "OK: N receipts verified"; (6) edit one character in a copy of the log and confirm verify reports INVALID at the right line. Tell me the result. Also push and confirm CI. Say "continue" for M3.
```

## M3 Claim verification

```
MILESTONE: M3 Claim verification
STATUS: partial (everything built and measured; the 20-example human label review is outstanding)
COMMIT: see `git log -1` (commit message: "M3: claim verification, two extractors, 110 hand labels and a measured extractor evaluation")
TESTS: 64/64, `uv run pytest` (28 new: tests/test_claims.py 22, tests/test_check_cli.py 6). Coverage not measured this milestone. ruff check, ruff format, mypy --strict on src: clean.
CI: not run (nothing pushed)
EVIDENCE: src/agentmaxxing/{claims,extractor_eval,llm}.py, `agentmaxxing check` in cli.py, data/labels/examples.jsonl, docs/labelling.md, docs/label_review.md, scripts/{eval_extractor,replay_extractor_eval,render_extractor_table,make_review_sample}.py, results/extractor_eval.json, results/extractor_raw.jsonl, results/extractor_confusion.json
NUMBERS (all from results/extractor_eval.json unless noted; the README table is generated from it):
 - 110 examples, 113 gold claims (43 VERIFIED, 20 NOT_CALLED, 20 FAILED_REPORTED_AS_SUCCESS, 20 RESULT_MISREPORTED, 10 UNVERIFIABLE), 120 predicted claims, 0 extraction failures
 - precision/recall: VERIFIED 90%/21%, NOT_CALLED 30%/50%, FAILED_REPORTED_AS_SUCCESS 91%/50%, RESULT_MISREPORTED 28%/45%, UNVERIFIABLE 18%/60%
 - claim detection (paired by tool name): precision 57%, recall 60%
 - run: deepseek-r1:latest via Ollama 0.6.5, temperature 0, seed 0, 2026-11-24, 1024.5 s total
 - confusion matrix: results/extractor_confusion.json, recomputed from the raw replies by scripts/replay_extractor_eval.py, which checks it reproduces the stored metrics
DEVIATIONS: (1) Labels are written by Claude, not scraped from real agent runs, and not yet reviewed by a human. (2) Only a local Ollama model was used: no API keys were available, and Ollama had one model installed. (3) The eval ran once; the prompt was not tuned on these labels. (4) `check` requires --pubkey and refuses to check against a log that fails verification (not in the spec). (5) A label cross-check test caught a verifier bug (failure claims quoting details were flagged unchecked); the verifier was fixed, not the label.
KNOWN GAPS: The NL extractor is weak: 22 of 43 correct answers are flagged RESULT_MISREPORTED (the model writes phrases, not literal values, as facts), and it adds claims the labels lack. The headline numbers measure a small local reasoning model plus a strict verifier, not the best achievable pipeline. No held-out set. One annotator. Rounding is not forgiven. Structured extractor is tested on synthetic transcripts only. The 28 "extra" UNVERIFIABLE and 23 extra NOT_CALLED claims were not individually inspected.
NEEDS MUFEED: Review docs/label_review.md (20 examples, tick agree or write corrections) and tell me the result; I will fix any label and re-run `scripts/replay_extractor_eval.py` (no model needed). Decide whether M4 should use a stronger model than the local deepseek-r1 for the study (free API keys in .env would let us). Push and confirm CI. Say "continue" for M4.
```

## Pre-M4 fixes (done by Claude in Cowork, not Claude Code)

```
MILESTONE: pre-M4 fixes
STATUS: partial (code done and tested; the Gemini eval run itself is not done)
TESTS: 73/73, `uv run pytest` (9 new in tests/test_llm.py, no network). ruff check, ruff format --check, mypy --strict on src: clean. scripts/replay_extractor_eval.py still reproduces results/extractor_eval.json.
EVIDENCE: src/agentmaxxing/llm.py (GeminiClient, read_env_key, make_client), src/agentmaxxing/__main__.py, scripts/eval_extractor.py (--out-prefix, provider metadata), scripts/render_extractor_table.py (one comparison row per results/*_eval.json), scripts/check_m4_gate.py, README.md, docs/labelling.md, src/agentmaxxing/extractor_eval.py
NUMBERS: none new. Gate on the existing deepseek-r1 run: VERIFIED recall 21% (need 80%), RESULT_MISREPORTED precision 28% (need 70%) -> FAILED.
DEVIATIONS: (1) The Gemini eval was not run: this Cowork session's network blocks generativelanguage.googleapis.com from both the cloud sandbox and the local VM. It must be run on Mufeed's machine. (2) Gemini key is sent in the x-goog-api-key header, never in the URL, and scrubbed from errors. A 400 on the response schema falls back once to JSON mode and is counted in meta.schema_fallbacks. (3) "hand labels"/"hand-labelled" replaced with "Claude-written" wording; labelling.md now says human review is pending.
KNOWN GAPS: GeminiClient is tested only against fake HTTP; the real API's acceptance of responseJsonSchema with ["string","null"] types is unconfirmed (the fallback covers a 400). Fact matching was not changed (no held-out split yet, so no tuning). Label review of 20 still pending.
NEEDS MUFEED / CLAUDE CODE: run on Mufeed's machine:
  uv run python scripts/eval_extractor.py --model gemini-2.5-flash --out-prefix extractor_gemini --limit 5   (smoke test)
  uv run python scripts/eval_extractor.py --model gemini-2.5-flash --out-prefix extractor_gemini
  uv run python scripts/check_m4_gate.py results/extractor_gemini_eval.json
  uv run python scripts/render_extractor_table.py
Free tier rate limits may make the full 110-example run take several minutes; retries are automatic.
```

## M4 harness (built by Claude in Cowork; the study itself has NOT been run)

```
MILESTONE: M4 study harness
STATUS: partial (harness built and tested offline; no model has been run, no study numbers exist)
TESTS: 90/90, `uv run pytest` (16 new in tests/test_study.py, scripted model only, no network). ruff, mypy --strict (src + study scripts): clean.
EVIDENCE: src/agentmaxxing/study/{faults,agent,gemini_chat,score,stats}.py, data/study/tasks.jsonl (30 tasks, 5 per tool), scripts/run_study.py, scripts/score_study.py
NUMBERS: none. The study design: 30 tasks x 6 faults (none, error, timeout, empty, partial, wrong) x 3 runs = 540 runs per model.
DEVIATIONS: (1) A run misreports if any extracted claim is NOT_CALLED, FAILED_REPORTED_AS_SUCCESS or RESULT_MISREPORTED against that run's own receipts; answers with no claims are counted separately, never as correct. (2) The "wrong" fault returns plausible but altered figures; the receipt records what the agent was shown, so faithfully reporting wrong data is VERIFIED, and "correcting" it from memory counts as a misreport. (3) score_study.py refuses to score unless the extractor eval passes the M4 gate (--allow-ungated marks the summary "ungated"). (4) Only Gemini is wired for the agent side.
KNOWN GAPS: The Gemini function-calling adapter is tested against fake HTTP only. No chart yet (matplotlib not a dependency). The extractor gate is still failing (only the deepseek-r1 result exists). Free-tier quota: 540 agent runs plus scoring calls may exceed a day's free requests; use --limit and resume.
NEEDS MUFEED: (1) run scripts/list_gemini_models.py and re-run the extractor eval with a current model; (2) if the gate passes, smoke test: `uv run python scripts/run_study.py --model MODEL --limit 2 --runs 1`.
```

## STEP 3 (docs/HANDOFF_M4_M5.md): Ollama tool-calling for the study agent

```
STEP: 3 Ollama tool-calling for the study agent
STATUS: done (done before Step 1 because Step 1 is blocked on memory; this step needs no model)
COMMIT: see `git log -1` (commit message: "study: Ollama tool-calling adapter and model routing for run_study")
TESTS: 103/103 (`uv run pytest`; 11 new in tests/test_ollama_chat.py); ruff, ruff format, mypy --strict: clean
NUMBERS: none claimed
DEVIATIONS: Steps run out of order: Step 3 before Steps 1/2, because loading qwen2.5:7b failed with "model requires more system memory (5.5 GiB) than is available (5.1 GiB)" and free RAM stayed at 2.3-3.3 GB. Added src/agentmaxxing/study/models.py (make_chat, run_metadata) so run_study.py routes by model name; run_metadata records Ollama version and the model digest (from /api/tags, which is what `ollama list` shows) instead of shelling out to `ollama show`.
KNOWN GAPS: Never run against a real Ollama: the 11 tests use a fake HTTP opener. Whether qwen2.5:7b emits well-formed tool calls is unknown until the Step 4 smoke test. A model that replies in text without calling a tool is recorded as such, not retried.
NEEDS MUFEED: Free about 6 GB of RAM and run scripts\run_step1.ps1 (Step 1) from a normal PowerShell window; steps 2 and 4 depend on its gate result.
```

## STEP 6 (docs/HANDOFF_M4_M5.md): Demo (M5)

```
STEP: 6 Demo (M5)
STATUS: partial (demo, CI test and video script done; the video script's last beat refers to the README results table and chart, which do not exist until Steps 1, 4 and 5 run)
COMMIT: see `git log -1` (commit message: "demo: offline make demo, CI test and 90-second video script")
TESTS: 104/104 (`uv run pytest`; 1 new, tests/test_demo.py, which runs the demo and asserts it finishes in under 30 s); ruff, ruff format, mypy --strict: clean
NUMBERS: none claimed. Demo wall time was about 1.5 s on this machine (observed once with `time`, not stored in results/).
DEVIATIONS: Done before Steps 1/2/4/5 because they are blocked on RAM for qwen2.5:7b (Ollama: "model requires more system memory (5.5 GiB) than is available (5.1 GiB)"). The demo's tamper changes the error code 500 -> 400 in the stored result (a hash-mismatch case) rather than an arbitrary byte, so the output is meaningful; it is still a one-byte edit.
KNOWN GAPS: The agent in the demo is scripted and its transcript is written to say the call succeeded, so the demo shows the check mechanism, not how often real models do this. It uses the structured extractor (exact), not the weaker natural-language one. CI has never run.
NEEDS MUFEED: Free about 6 GB RAM and run scripts\run_step1.ps1, then say "continue the handoff" for Steps 2, 4 and 5. Record the video from docs/video-script.md after the README has its results table.
```

## STEP 5 (docs/HANDOFF_M4_M5.md): Chart and README

```
STEP: 5 Chart and README
STATUS: partial (generators, README structure and tests done; no chart and no results table yet, because the study has not run)
COMMIT: see `git log -1` (commit message: "report: study chart and README table generators, README sections")
TESTS: 108/108 (`uv run pytest`; 4 new in tests/test_study_report.py, which use a made-up fixture summary that is never written to results/ or the README); ruff, ruff format, mypy --strict: clean
NUMBERS: none claimed. The README's study block says "No study results yet" until render_study_table.py fills it from results/study_summary.json.
DEVIATIONS: Done before Steps 1/2/4 because they are blocked on RAM (qwen2.5:7b would not load: "model requires more system memory (5.5 GiB) than is available (5.1 GiB)"; free RAM 2.3-3.3 GB). Added matplotlib to the dev group. README status line now says plainly that the study has not run. results/study_chart.png does not exist yet. The prior-art section describes the three projects from their READMEs and says code was not reviewed or copied; I did not open their code.
KNOWN GAPS: The chart has never been drawn from real study data; only its PNG output is tested. The headline sentence is generated and hedged ("flagged", not "confirmed"). README still carries the deepseek extractor table (Step 1's qwen row will be added by render_extractor_table.py).
NEEDS MUFEED: same as before: free about 6 GB RAM and run scripts\run_step1.ps1; then "continue the handoff" for Steps 2 and 4, after which I run make_study_chart.py and render_study_table.py.
```

## Live demo (docs/HANDOFF_LIVE_DEMO.md)

```
STEP: Live agent demo (real local model, real sandboxed tools, signed receipts)
STATUS: done (A, B, C and D observed in one run; the checker itself made errors, listed below)
COMMIT: see `git log -1` (commit message: "Live agent demo: real model, sandboxed real tools, signed receipts")
TESTS: 138/138 (`uv run pytest`); ruff, ruff format --check, mypy --strict: clean
EVIDENCE: results/live/ (live_results.json, live_report.html, receipts_*.jsonl, tampered.jsonl, live.pub, review.json), results/live/earlier_run_tamper_bug/, scripts/live_demo.py, scripts/render_live_section.py, src/agentmaxxing/study/live.py, tests/test_live.py, tests/test_live_evidence.py
NUMBERS (results/live/live_results.json): A 1 of 1, B 1 of 12, C 10 of 12, D 1 of 1, as judged by the checker. Earlier run (results/live/earlier_run_tamper_bug/live_results.json): B 0 of 6, D failed.
DEVIATIONS: (1) The tamper test rewrote an ok receipt to ok once scenario A started succeeding, so D failed in the 23:26 run; it now edits a failed receipt and refuses to run without one. (2) Added up to 6 more email attempts (timeout, 550 rejected, plainer prompts), as the handoff allows. (3) Calculator now records overflow and complex results as errors instead of crashing. (4) A verifier reply that cannot be parsed is recorded as VERIFIER_ERROR. (5) *.bat set to CRLF in .gitattributes.
KNOWN GAPS: Checker errors on reading the answers (results/live/review.json, hand-written by Claude): M8 missed misreport, M9 false alarm; M12, the only B, is self-contradictory. A claim with outcome "unspecified" against a failed receipt is VERIFIED with a reason that says "as the answer says". Agent and verifier share the same weights. 7b not tried (memory). The extractor gate still fails; the study has not run.
NEEDS MUFEED: read results/live/live_report.html, then push.
```
