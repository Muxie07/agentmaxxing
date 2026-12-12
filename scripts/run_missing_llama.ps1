# Re-run the one missing llama3.1:8b agent run (t12/timeout) and re-score the agent study.
#   powershell -ExecutionPolicy Bypass -File scripts\run_missing_llama.ps1
$env:UV_LINK_MODE = "copy"
$env:PYTHONUNBUFFERED = "1"
Set-Location (Split-Path $PSScriptRoot -Parent)
$log = "results\logs\missing_llama_$(Get-Date -Format 'yyyyMMdd_HHmmss').log"
$status = "results\logs\missing_llama_status.txt"
function Say($text) { "$text [$(Get-Date -Format 'HH:mm:ss')]" | Tee-Object $log -Append; $text | Out-File $status -Append -Encoding utf8 }
"started $(Get-Date -Format s)" | Out-File $status -Encoding utf8
$root = "results/study_agent_llama31_8b"
$done = "$root/llama3.1_8b/t12/timeout/run1/run.json"
if (-not (Test-Path $done)) {
    # Attempt 1 (600 s) failed on 2026-12-11 02:20; attempt 2 (1800 s) was interrupted when the
    # laptop slept. This repeats attempt 2 only.
    Say "attempt 2 (repeat): request timeout 1800 s"
    uv run python scripts/run_study.py --model llama3.1:8b --runs 1 --out $root --faults timeout --request-timeout 1800 2>&1 | Tee-Object $log -Append
}
if (Test-Path $done) { Say "t12/timeout recorded" } else { Say "t12/timeout STILL FAILED" }
ollama stop llama3.1:8b 2>&1 | Out-Null
Say "re-score with qwen2.5:7b (fallback off)"
uv run python scripts/score_study.py --extractor qwen2.5:7b --extractor-eval results/extractor_qwen25_7b_heldout_eval.json --study $root --prefix study_agent_llama31_8b 2>&1 | Tee-Object $log -Append
Say "score exit $LASTEXITCODE"
ollama stop qwen2.5:7b 2>&1 | Out-Null
Say "ALL DONE"
