# Follow-up experiments B and A (model work only; no agent re-runs).
#   powershell -ExecutionPolicy Bypass -File scripts\run_experiments.ps1
# B: independent extractor (llama3.1:8b, else gemma3:4b): held-out gate, then re-score the 360 runs.
# A: re-score the 360 runs with qwen2.5:7b so every claim, verdict and reason is stored.
$env:UV_LINK_MODE = "copy"
$env:PYTHONUNBUFFERED = "1"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force results\logs | Out-Null
$log = "results\logs\experiments_$(Get-Date -Format 'yyyyMMdd_HHmmss').log"
$status = "results\logs\experiments_status.txt"
function Say($text) { "$text [$(Get-Date -Format 'HH:mm:ss')]" | Tee-Object $log -Append; $text | Out-File $status -Append -Encoding utf8 }
"started $(Get-Date -Format s)" | Out-File $status -Encoding utf8

# ---- B: independent extractor
$chosen = $null
foreach ($pair in @(@("llama3.1:8b", "llama31_8b"), @("gemma3:4b", "gemma3_4b"))) {
    $m = $pair[0]; $slug = $pair[1]
    Say "B: pull $m"
    ollama pull $m 2>&1 | Out-File $log -Append -Encoding utf8
    if ($LASTEXITCODE -ne 0) { Say "B: pull FAILED for $m"; continue }
    Say "B: held-out eval with $m"
    uv run python scripts/eval_extractor.py --model $m --labels data/labels/heldout.jsonl --out-prefix "extractor_${slug}_heldout" 2>&1 | Tee-Object $log -Append
    if ($LASTEXITCODE -eq 0) { $chosen = $pair; Say "B: eval OK with $m"; break }
    Say "B: eval FAILED with $m (exit $LASTEXITCODE), trying the next model"
    ollama stop $m 2>&1 | Out-Null
}
if ($null -eq $chosen) { Say "B: no independent extractor could run; skipping B" }
else {
    $m = $chosen[0]; $slug = $chosen[1]
    uv run python scripts/check_m4_gate.py "results/extractor_${slug}_heldout_eval.json" 2>&1 | Tee-Object $log -Append
    Say "B: gate exit $LASTEXITCODE (0 = passed) for $m"
    Say "B: re-score 360 runs with $m"
    uv run python scripts/score_study.py --extractor $m --extractor-eval "results/extractor_${slug}_heldout_eval.json" --allow-ungated --prefix "study_$slug" 2>&1 | Tee-Object $log -Append
    Say "B: score exit $LASTEXITCODE"
    ollama stop $m 2>&1 | Out-Null
}

# ---- A: re-score with qwen2.5:7b, keeping claims (written beside the original, compared later)
Say "A: re-score 360 runs with qwen2.5:7b"
uv run python scripts/score_study.py --extractor qwen2.5:7b --extractor-eval results/extractor_qwen25_7b_heldout_eval.json --prefix study_rescored_qwen25_7b 2>&1 | Tee-Object $log -Append
Say "A: score exit $LASTEXITCODE"
ollama stop qwen2.5:7b 2>&1 | Out-Null
Say "ALL DONE"
