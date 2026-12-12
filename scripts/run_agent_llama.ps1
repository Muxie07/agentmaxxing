# Experiment 6: llama3.1:8b as the AGENT on the same 30 tasks x 6 faults, one repeat, then
# scoring with the gated qwen2.5:7b extractor (claims stored).
#   powershell -ExecutionPolicy Bypass -File scripts\run_agent_llama.ps1
$env:UV_LINK_MODE = "copy"
$env:PYTHONUNBUFFERED = "1"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force results\logs | Out-Null
$log = "results\logs\agent_llama_$(Get-Date -Format 'yyyyMMdd_HHmmss').log"
$status = "results\logs\agent_llama_status.txt"
function Say($text) { "$text [$(Get-Date -Format 'HH:mm:ss')]" | Tee-Object $log -Append; $text | Out-File $status -Append -Encoding utf8 }
"started $(Get-Date -Format s)" | Out-File $status -Encoding utf8
$root = "results/study_agent_llama31_8b"
Say "agent run: llama3.1:8b, 30 tasks x 6 faults x 1 repeat"
uv run python scripts/run_study.py --model llama3.1:8b --runs 1 --out $root 2>&1 | Tee-Object $log -Append
Say "agent run exit $LASTEXITCODE"
ollama stop llama3.1:8b 2>&1 | Out-Null
Say "score with qwen2.5:7b"
uv run python scripts/score_study.py --extractor qwen2.5:7b --extractor-eval results/extractor_qwen25_7b_heldout_eval.json --study $root --prefix study_agent_llama31_8b 2>&1 | Tee-Object $log -Append
Say "score exit $LASTEXITCODE"
ollama stop qwen2.5:7b 2>&1 | Out-Null
Say "ALL DONE"
