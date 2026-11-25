# Live demo: real local model + real sandboxed tools. Log: live-output\console.log
#   powershell -ExecutionPolicy Bypass -File scripts\run_live.ps1
$env:UV_LINK_MODE = "copy"
$env:PYTHONUNBUFFERED = "1"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force live-output | Out-Null
uv run python scripts/live_demo.py 2>&1 | Tee-Object live-output\console.log
"exit code: $LASTEXITCODE" | Tee-Object live-output\console.log -Append
