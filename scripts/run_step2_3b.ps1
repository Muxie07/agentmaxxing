# Step 2: re-run the extractor (qwen2.5:3b) on dev and held-out separately, then the M4 gate on held-out.
#   powershell -ExecutionPolicy Bypass -File scripts\run_step2_3b.ps1
$env:UV_LINK_MODE = "copy"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force results\logs | Out-Null
$log = "results\logs\step2_$(Get-Date -Format 'yyyyMMdd_HHmmss').log"
"== dev (60)" | Tee-Object $log
uv run python scripts/eval_extractor.py --model qwen2.5:3b --labels data/labels/dev.jsonl --out-prefix extractor_qwen25_3b_dev 2>&1 | Tee-Object $log -Append
if ($LASTEXITCODE -ne 0) { "dev run failed" | Tee-Object $log -Append; exit 1 }
"== held-out (50)" | Tee-Object $log -Append
uv run python scripts/eval_extractor.py --model qwen2.5:3b --labels data/labels/heldout.jsonl --out-prefix extractor_qwen25_3b_heldout 2>&1 | Tee-Object $log -Append
if ($LASTEXITCODE -ne 0) { "held-out run failed" | Tee-Object $log -Append; exit 1 }
"== M4 gate on HELD-OUT" | Tee-Object $log -Append
uv run python scripts/check_m4_gate.py results/extractor_qwen25_3b_heldout_eval.json 2>&1 | Tee-Object $log -Append
"Done. Log: $log" | Tee-Object $log -Append
