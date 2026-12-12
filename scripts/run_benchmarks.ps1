# Environment record now; benchmarks after the scoring run (RUN_EXPERIMENTS) has finished,
# so Ollama's CPU load does not distort the timings.
#   powershell -ExecutionPolicy Bypass -File scripts\run_benchmarks.ps1
$env:UV_LINK_MODE = "copy"
$env:PYTHONUNBUFFERED = "1"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force results\logs, results\bench | Out-Null
$log = "results\logs\bench_$(Get-Date -Format 'yyyyMMdd_HHmmss').log"
$status = "results\logs\bench_status.txt"
function Say($text) { "$text [$(Get-Date -Format 'HH:mm:ss')]" | Tee-Object $log -Append; $text | Out-File $status -Append -Encoding utf8 }
"started $(Get-Date -Format s)" | Out-File $status -Encoding utf8
Say "environment"
uv run python scripts/collect_environment.py 2>&1 | Tee-Object $log -Append
Say "environment exit $LASTEXITCODE"
$exp = "results\logs\experiments_status.txt"
while ((Test-Path $exp) -and -not (Select-String -Path $exp -Pattern "ALL DONE" -Quiet)) {
    Say "waiting for the scoring run to finish"
    Start-Sleep -Seconds 120
}
ollama stop qwen2.5:7b 2>&1 | Out-Null
ollama stop llama3.1:8b 2>&1 | Out-Null
Start-Sleep -Seconds 10
Say "proxy benchmark"
uv run python scripts/bench_proxy.py 2>&1 | Tee-Object $log -Append
Say "proxy exit $LASTEXITCODE"
Say "verify benchmark"
uv run python scripts/bench_verify.py 2>&1 | Tee-Object $log -Append
Say "verify exit $LASTEXITCODE"
Say "ALL DONE"
