"""Record the hardware and software the results were produced on: results/environment.json.

    uv run python scripts/collect_environment.py

Runs systeminfo, PowerShell CIM queries (CPU, GPU), nvidia-smi when present, `ollama show` for
each model, and Ollama's /api/tags for digests. Only the fields below are kept: no host name,
user name, network adapters or hotfix list from systeminfo is written. The raw `ollama show`
text is kept so the parameter count and quantisation can be checked.
"""

from __future__ import annotations

import json
import platform
import re
import subprocess
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MODELS = ("qwen2.5:7b", "qwen2.5:3b", "llama3.1:8b")
HOST = "http://localhost:11434"


def run(cmd: list[str], timeout: float = 120) -> str | None:
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, check=False, errors="replace"
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return proc.stdout if proc.returncode == 0 else None


def field(text: str | None, name: str) -> str | None:
    if not text:
        return None
    m = re.search(rf"^{re.escape(name)}:\s*(.+)$", text, re.MULTILINE)
    return m.group(1).strip() if m else None


def powershell_json(query: str) -> Any:
    out = run(["powershell", "-NoProfile", "-Command", f"{query} | ConvertTo-Json -Compress"])
    if not out:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [] if value is None else [value]


def gpu_info() -> list[dict[str, Any]]:
    smi = run(
        ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"]
    )
    if smi:
        gpus = []
        for line in smi.strip().splitlines():
            name, mem, driver = (x.strip() for x in line.split(","))
            gpus.append({"name": name, "vram": mem, "driver": driver, "source": "nvidia-smi"})
        return gpus
    cim = powershell_json(
        "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion"
    )
    gpus = []
    for g in as_list(cim):
        ram = g.get("AdapterRAM")
        gpus.append(
            {
                "name": g.get("Name"),
                "vram": f"{ram / 2**30:.1f} GiB (WMI AdapterRAM; capped at 4 GiB, "
                "and shared memory for integrated GPUs)"
                if isinstance(ram, int) and ram > 0
                else "not reported",
                "driver": g.get("DriverVersion"),
                "source": "Win32_VideoController",
            }
        )
    return gpus


def ollama_models() -> dict[str, Any]:
    digests: dict[str, str] = {}
    version = None
    try:
        with urllib.request.urlopen(f"{HOST}/api/tags", timeout=10) as r:  # noqa: S310
            for m in json.load(r).get("models", []):
                digests[m.get("name")] = m.get("digest")
        with urllib.request.urlopen(f"{HOST}/api/version", timeout=10) as r:  # noqa: S310
            version = json.load(r).get("version")
    except OSError:
        pass
    models: dict[str, Any] = {}
    for name in MODELS:
        text = run(["ollama", "show", name])
        params = re.search(r"parameters\s+(\S+)", text or "")
        quant = re.search(r"quantization\s+(\S+)", text or "")
        ctx = re.search(r"context length\s+(\S+)", text or "")
        models[name] = {
            "installed": text is not None,
            "parameters": params.group(1) if params else None,
            "quantization": quant.group(1) if quant else None,
            "context_length": ctx.group(1) if ctx else None,
            "digest": digests.get(name),
            "ollama_show": text.strip() if text else None,
        }
    return {"ollama_version": version, "models": models}


def main() -> int:
    info = run(["systeminfo"], timeout=180)
    cpu = as_list(
        powershell_json(
            "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,"
            "NumberOfLogicalProcessors,MaxClockSpeed"
        )
    )
    ram = field(info, "Total Physical Memory")
    env = {
        "date_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "os": {
            "name": field(info, "OS Name") or platform.system(),
            "version_build": field(info, "OS Version") or platform.version(),
            "system_type": field(info, "System Type") or platform.machine(),
        },
        "cpu": [
            {
                "model": c.get("Name", "").strip(),
                "cores": c.get("NumberOfCores"),
                "threads": c.get("NumberOfLogicalProcessors"),
                "max_clock_mhz": c.get("MaxClockSpeed"),
            }
            for c in cpu
        ]
        or [{"model": platform.processor() or None, "cores": None, "threads": None}],
        "ram_total": ram,
        "gpu": gpu_info() or "none",
        "python": platform.python_version(),
        **ollama_models(),
        "sources": "systeminfo (selected fields only), Get-CimInstance Win32_Processor and "
        "Win32_VideoController, nvidia-smi if present, ollama show, Ollama /api/tags",
    }
    out = ROOT / "results/environment.json"
    out.write_text(json.dumps(env, indent=2, ensure_ascii=False) + "\n", "utf-8", newline="\n")
    print(json.dumps({k: v for k, v in env.items() if k != "models"}, indent=2))
    for name, m in env["models"].items():
        print(f"{name}: {m['parameters']} {m['quantization']} {m['digest']}")
    print(f"wrote {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
