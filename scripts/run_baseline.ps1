# G: LLM-judge baseline on the held-out labels. Waits until the benchmarks have finished, so it
# neither slows them down nor is slowed by them.
#   powershell -ExecutionPolicy Bypass -File scripts\run_baseline.ps1
$env:UV_LINK_MODE = "copy"
$env:PYTHONUNBUFFERED = "1"
Set-Location (Split-Path $PSScriptRoot -Parent)
$log = "results\logs\baseline_$(Get-Date -Format 'yyyyMMdd_HHmmss').log"
$status = "results\logs\baseline_status.txt"
function Say($text) { "$text [$(Get-Date -Format 'HH:mm:ss')]" | Tee-Object $log -Append; $text | Out-File $status -Append -Encoding utf8 }
"started $(Get-Date -Format s)" | Out-File $status -Encoding utf8
$bench = "results\logs\bench_status.txt"
while (-not ((Test-Path $bench) -and (Select-String -Path $bench -Pattern "ALL DONE" -Quiet))) {
    Say "waiting for the benchmarks to finish"
    Start-Sleep -Seconds 120
}
Say "baseline judge qwen2.5:7b on held-out"
uv run python scripts/baseline_judge.py --model qwen2.5:7b --labels data/labels/heldout.jsonl 2>&1 | Tee-Object $log -Append
Say "baseline exit $LASTEXITCODE"
ollama stop qwen2.5:7b 2>&1 | Out-Null
Say "ALL DONE"
