# The study on qwen2.5:7b. Run ONLY after the held-out gate passed (it did: 85% / 78%).
#   powershell -ExecutionPolicy Bypass -File scripts\run_study_7b.ps1
$env:UV_LINK_MODE = "copy"
$env:PYTHONUNBUFFERED = "1"
Set-Location (Split-Path $PSScriptRoot -Parent)
$log = "results\logs\study_$(Get-Date -Format 'yyyyMMdd_HHmmss').log"
$m = "qwen2.5:7b"
uv run python scripts/check_m4_gate.py results/extractor_qwen25_7b_heldout_eval.json 2>&1 | Tee-Object $log
if ($LASTEXITCODE -ne 0) { "Gate not passed; study not run." | Tee-Object $log -Append; exit 2 }
foreach ($runs in 1, 2) {
    "=== study repeats=$runs [$(Get-Date -Format 'HH:mm:ss')]" | Tee-Object $log -Append
    uv run python scripts/run_study.py --model $m --runs $runs 2>&1 | Tee-Object $log -Append
    "=== score [$(Get-Date -Format 'HH:mm:ss')]" | Tee-Object $log -Append
    uv run python scripts/score_study.py --extractor $m --extractor-eval results/extractor_qwen25_7b_heldout_eval.json 2>&1 | Tee-Object $log -Append
    uv run python scripts/make_study_chart.py 2>&1 | Tee-Object $log -Append
    uv run python scripts/render_study_table.py 2>&1 | Tee-Object $log -Append
    "=== checkpoint: results for repeats=$runs written [$(Get-Date -Format 'HH:mm:ss')]" | Tee-Object $log -Append
}
"=== ALL DONE [$(Get-Date -Format 'HH:mm:ss')]" | Tee-Object $log -Append
