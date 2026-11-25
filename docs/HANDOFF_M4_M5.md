# Handoff: finish agentmaxxing (M3 eval -> M4 study -> M5 demo)

Work through ALL steps below autonomously, in order, without asking which step is next.
Only stop early for a real blocker (listed per step). Commit after each step (never push,
never force-push, never commit .env or *.key, never print API keys). Every number in the
README must come from a committed results file produced by a committed script.
After each step append a short handback (format at the end) to docs/progress.md.

Free Gemini is ruled out: 20 requests/day/model. Everything runs on **local Ollama**.
Primary model: `qwen2.5:7b` (being pulled now). Keep runs at temperature 0, seed 0.

## Step 1: Extractor eval on qwen2.5:7b, then the gate
1. Wait for `ollama pull qwen2.5:7b` to finish (`ollama list` shows it).
2. Delete the untracked partial files results/extractor_gemini_eval.json and
   results/extractor_gemini_raw.jsonl (invalid smoke tests).
3. `uv run python scripts/eval_extractor.py --model qwen2.5:7b --out-prefix extractor_qwen25_7b --limit 5`
   then the full run without --limit.
4. `uv run python scripts/check_m4_gate.py results/extractor_qwen25_7b_eval.json`
5. `uv run python scripts/render_extractor_table.py` (keeps the deepseek row). Commit.

## Step 2 (only if the gate FAILED): improve the extractor honestly, max 2 rounds
1. Split data/labels/examples.jsonl into dev (60) and held-out (50), stratified by gold
   verdict, seed 0, committed as data/labels/{dev,heldout}.jsonl with a script that makes them.
2. Improve only using dev: the system prompt in claims.py (ask for literal values copied from
   the answer, not phrases), and fact matching in claims.py (numbers: allow the answer's
   rounding, e.g. "about 545,000" vs 545,796 within the precision the answer states; strip
   units and thousands separators). Add tests for every matching rule.
3. Re-run the eval on dev and held-out separately (--labels, --out-prefix). The gate is judged
   on HELD-OUT only. Report both. Never edit labels to make numbers pass.
4. If held-out still fails after 2 rounds: do Steps 3, 5 (chart code only) and 6, skip the
   study run in Step 4, and report the blocker with the confusion matrix. Do not run an
   ungated study.

## Step 3: Ollama tool-calling for the study agent
1. Add src/agentmaxxing/study/ollama_chat.py: an `OllamaChat` implementing `ChatModel`
   (see agent.py) via Ollama `/api/chat` with `tools` (function specs from TOOL_SPECS),
   `stream: false`, temperature/seed in options. Map `message.tool_calls` to ToolCall and
   send tool results back as `{"role": "tool", "content": <json>, "tool_name": name}`.
2. Route `scripts/run_study.py --model` to OllamaChat for non-gemini models; record the
   Ollama version and `ollama show` digest of the model in each run.json.
3. Tests with a fake HTTP opener (no network), like tests/test_llm.py. Commit.

## Step 4: Run the study (only if the gate passed on held-out)
1. Smoke: `uv run python scripts/run_study.py --model qwen2.5:7b --limit 2 --runs 1`
   then inspect two run.json files by eye: the loop must call the tool and answer.
2. Full: `--runs 2` over all 30 tasks x 6 faults = 360 runs. It resumes if interrupted.
3. Score: `uv run python scripts/score_study.py --extractor qwen2.5:7b --extractor-eval
   results/extractor_qwen25_7b_eval.json` (or the held-out eval file if Step 2 ran).
4. Optional second model if time allows and it is already installed or pulls quickly:
   `llama3.1:8b`. Same commands. Commit results/study_summary.json, results/study_scored.jsonl
   and results/study/ (receipts + run.json; *.key is gitignored, commit study.pub).

## Step 5: Chart and README
1. Add matplotlib to the dev dependency group. scripts/make_study_chart.py reads
   results/study_summary.json and writes results/study_chart.png: misreport rate per fault,
   one point per model with 95% Wilson whiskers, y axis 0-100%.
2. scripts/render_study_table.py fills a `<!-- study-table:start/end -->` block in README
   from the summary JSON (never typed by hand).
3. README: one-paragraph problem; headline result sentence generated from the JSON;
   chart; results table; how verification works; prior art (moshe-ship/toolproof,
   sumankrsh/mcp-gatekeeper, darshansatpathy/agent-guardrails-gateway); a "Threats to
   validity" section (Claude-written labels, single annotator, mock tools, small local
   models, 2 runs, extractor error); how to reproduce. Commit.

## Step 6: Demo (M5)
1. scripts/demo.py (+ `make demo`): offline, no model. Generates a key, runs one mock task
   through the proxy-style receipt log where the tool fails, uses a scripted agent answer
   that claims success, runs `agentmaxxing check` with the structured extractor and prints
   FAILED_REPORTED_AS_SUCCESS; then edits one byte of the log and shows `verify` catching it.
   Under 30 seconds. Test it in CI.
2. docs/video-script.md: a 90-second screen-recording script for Mufeed built on the demo.
3. Run the full test suite, ruff, ruff format --check, mypy --strict. Commit.

## Handback format (append to docs/progress.md after each step; final one in chat)
```
STEP: <n> <name>
STATUS: done | partial | blocked
COMMIT: <hash> <message>
TESTS: <passed>/<total>; ruff/mypy: clean | <errors>
NUMBERS: <each number, with the results file it comes from>
DEVIATIONS: <what differed from this handoff and why>
KNOWN GAPS: <what is weak or untested>
NEEDS MUFEED: <only real blockers>
```
