# FINAL pipeline on qwen2.5:7b. Stops at the gate: the study only runs if held-out passes.
#   powershell -ExecutionPolicy Bypass -File scripts\run_final.ps1
$env:UV_LINK_MODE = "copy"
$env:PYTHONUNBUFFERED = "1"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force results\logs | Out-Null
$log = "results\logs\final_$(Get-Date -Format 'yyyyMMdd_HHmmss').log"
function Step($name, $cmd) {
    "`n=== $name  [$(Get-Date -Format 'HH:mm:ss')]" | Tee-Object $log -Append
    Invoke-Expression "$cmd 2>&1" | Tee-Object $log -Append
    return $LASTEXITCODE
}
$free = [math]::Round((Get-Counter '\Memory\Available MBytes').CounterSamples[0].CookedValue / 1024, 1)
"Available memory: $free GB (qwen2.5:7b needs about 5.5)" | Tee-Object $log
if ($free -lt 5.0) { "Not enough free memory for 7b. Close apps and rerun." | Tee-Object $log -Append; exit 1 }
$m = "qwen2.5:7b"
Step "held-out eval (7b)" "uv run python scripts/eval_extractor.py --model $m --labels data/labels/heldout.jsonl --out-prefix extractor_qwen25_7b_heldout" | Out-Null
if (-not (Test-Path results\extractor_qwen25_7b_heldout_eval.json)) { "held-out eval did not finish" | Tee-Object $log -Append; exit 1 }
Step "dev eval (7b)" "uv run python scripts/eval_extractor.py --model $m --labels data/labels/dev.jsonl --out-prefix extractor_qwen25_7b_dev" | Out-Null
$g = Step "M4 GATE on held-out" "uv run python scripts/check_m4_gate.py results/extractor_qwen25_7b_heldout_eval.json"
if ($g -ne 0) { "GATE FAILED on 7b. Study NOT run. See results\extractor_qwen25_7b_heldout_eval.json" | Tee-Object $log -Append; exit 2 }
"GATE PASSED. Starting the study." | Tee-Object $log -Append
foreach ($runs in 1, 2) {
    Step "study run, repeats=$runs" "uv run python scripts/run_study.py --model $m --runs $runs" | Out-Null
    Step "score (repeats=$runs)" "uv run python scripts/score_study.py --extractor $m --extractor-eval results/extractor_qwen25_7b_heldout_eval.json" | Out-Null
    Step "chart" "uv run python scripts/make_study_chart.py" | Out-Null
    Step "table" "uv run python scripts/render_study_table.py" | Out-Null
    "=== checkpoint: results for repeats=$runs are written" | Tee-Object $log -Append
}
"=== ALL DONE [$(Get-Date -Format 'HH:mm:ss')]" | Tee-Object $log -Append
