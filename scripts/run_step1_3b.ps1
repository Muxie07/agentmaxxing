# Step 1 of docs/HANDOFF_M4_M5.md, run from plain PowerShell (no Claude Code needed).
#   powershell -ExecutionPolicy Bypass -File scripts\run_step1.ps1
# Smoke test (5 examples), then the full 110-example eval on qwen2.5:3b, then the M4 gate.
# Needs about 6 GB of available RAM. Does not touch README, commit or push.

$env:UV_LINK_MODE = "copy"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force results\logs | Out-Null
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$log = "results\logs\step1_$stamp.log"

# "Available" includes cached memory Windows gives back on demand; it is what Ollama checks.
$free = [math]::Round((Get-Counter '\Memory\Available MBytes').CounterSamples[0].CookedValue / 1024, 1)
"Available memory: $free GB (qwen2.5:3b needs about 2.5)" | Tee-Object $log
if ($free -lt 2.8) {
    "Need at least 2.8 GB available. Close Edge, Wispr Flow and Claude Code, then run this again." | Tee-Object $log -Append
    exit 1
}

ollama pull qwen2.5:3b 2>&1 | Tee-Object $log -Append
ollama list 2>&1 | Tee-Object $log -Append
if ($LASTEXITCODE -ne 0) { "Ollama is not running. Start the Ollama app and retry." | Tee-Object $log -Append; exit 1 }

"== smoke test (5 examples)" | Tee-Object $log -Append
uv run python scripts/eval_extractor.py --model qwen2.5:3b --out-prefix extractor_qwen25_3b_smoke --limit 5 2>&1 | Tee-Object $log -Append
if ($LASTEXITCODE -ne 0) { "Smoke test failed; stopping. See $log" | Tee-Object $log -Append; exit 1 }
Remove-Item results\extractor_qwen25_3b_smoke_eval.json, results\extractor_qwen25_3b_smoke_raw.jsonl -ErrorAction SilentlyContinue

"== full run (110 examples), about 30 minutes" | Tee-Object $log -Append
uv run python scripts/eval_extractor.py --model qwen2.5:3b --out-prefix extractor_qwen25_3b 2>&1 | Tee-Object $log -Append
if ($LASTEXITCODE -ne 0) { "Full run failed; see $log" | Tee-Object $log -Append; exit 1 }

"== M4 gate" | Tee-Object $log -Append
uv run python scripts/check_m4_gate.py results/extractor_qwen25_3b_eval.json 2>&1 | Tee-Object $log -Append
"Done. Log: $log" | Tee-Object $log -Append
