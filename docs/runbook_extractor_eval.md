# Runbook: Gemini extractor eval (for Claude Code)

Goal: produce a real `results/extractor_gemini_eval.json` with a current Gemini model, run the
M4 gate on it, and report back. Run commands only: **do not edit any code, do not push, do not
run render_extractor_table.py, do not commit results.** Never print or echo the API key.

Context: `gemini-2.5-flash` is retired for this key (404). `gemini-3.8-flash` is returning
HTTP 503 "high demand". The client already retries 503/429 six times with backoff and prints
each retry as a `[gemini]` line.

## Steps

Work in this repo folder (`agentmaxxing`). Try the models in this order, moving to the next
only when the current one fails the smoke test (step 1) because of 503/429/404 after all
retries:

1. `gemini-3.8-flash`
2. `gemini-3.7-flash`
3. `gemini-3.5-flash`
4. `gemma-4-31b-it`

For each model `M`:

1. Smoke test (5 examples):
   `uv run python scripts/eval_extractor.py --model M --out-prefix extractor_gemini --limit 5`
   - Passes if it ends with `wrote ...extractor_gemini_eval.json` and the file shows
     `"extraction_failures"` below 5. Check with:
     `uv run python -c "import json;d=json.load(open('results/extractor_gemini_eval.json'));print(d['meta']['model'],d['examples'],d['extraction_failures'])"`
   - If every call fails with 503 or 429, wait 2 minutes and try the same model once more,
     then move to the next model.
2. Full run (110 examples), same model:
   `uv run python scripts/eval_extractor.py --model M --out-prefix extractor_gemini`
   - If it stops part-way on 503/429, re-run the same command once after 5 minutes. If it
     fails again, report what happened and stop. Do not switch models mid-run.
3. Gate:
   `uv run python scripts/check_m4_gate.py results/extractor_gemini_eval.json`
4. Stop. Do not start M4.

## Report back (paste exactly this shape)

```
MODELS TRIED: <model: result> for each, e.g. gemini-3.8-flash: 503 x2, skipped
MODEL USED: <id>  (meta.model_version: <value>)
SMOKE TEST: <examples> examples, <failures> failures
FULL RUN: <examples> examples, <failures> extraction failures, <total_seconds>s, api_retries <n>, schema_fallbacks <n>
PER VERDICT: paste the "per_verdict" block from results/extractor_gemini_eval.json
CLAIM DETECTION: precision <x>, recall <y>
GATE OUTPUT: paste all lines printed by check_m4_gate.py
ERRORS: any [gemini] lines or tracebacks (no key)
```
