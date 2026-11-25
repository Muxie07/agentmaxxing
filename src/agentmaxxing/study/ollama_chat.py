"""Ollama tool-calling adapter for the study's agent loop (``/api/chat`` with ``tools``).

Standard library only. Assistant turns are replayed with the model's original message
(``raw``), so a model that emits tool calls sees exactly what it produced. Tool results go
back as ``{"role": "tool", "content": <json>, "tool_name": name}``.
"""

from __future__ import annotations

import copy
import json
import urllib.request
from collections.abc import Callable
from typing import Any

from ..llm import DEFAULT_HOST, OllamaError
from .agent import ModelTurn, ToolCall


def _tool_spec(spec: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": spec["name"],
            "description": spec["description"],
            "parameters": spec["parameters"],
        },
    }


def _content(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def to_messages(system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for m in messages:
        role = m["role"]
        if role == "user":
            out.append({"role": "user", "content": m["content"]})
        elif role == "tool":
            out.append({"role": "tool", "content": _content(m["content"]), "tool_name": m["name"]})
        elif m.get("raw") is not None:
            out.append(copy.deepcopy(m["raw"]))
        elif m.get("tool_calls"):
            out.append(
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {"function": {"name": c["name"], "arguments": c["args"]}}
                        for c in m["tool_calls"]
                    ],
                }
            )
        else:
            out.append({"role": "assistant", "content": m.get("content", "")})
    return out


def _arguments(value: Any) -> dict[str, Any]:
    """Models sometimes return arguments as a JSON string, or not at all."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


class OllamaChat:
    def __init__(
        self,
        model: str,
        *,
        host: str = DEFAULT_HOST,
        temperature: float = 0.0,
        seed: int = 0,
        timeout: float = 600.0,
        opener: Callable[..., Any] = urllib.request.urlopen,
    ) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self.temperature = temperature
        self.seed = seed
        self.timeout = timeout
        self._open = opener
        self.model_version: str | None = None  # the model's digest, once describe() has run
        self._described: dict[str, str | None] | None = None

    def _call(self, path: str, body: dict[str, Any] | None) -> Any:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            f"{self.host}{path}",
            data,
            {"Content-Type": "application/json"},
            method="POST" if body is not None else "GET",
        )
        try:
            with self._open(request, timeout=self.timeout) as response:
                return json.load(response)
        except OSError as exc:  # HTTPError is an OSError too
            detail = ""
            read = getattr(exc, "read", None)
            if callable(read):
                detail = read().decode("utf-8", "replace")[:300]
            raise OllamaError(
                f"Ollama {path} failed at {self.host}: {exc} {detail}".strip()
            ) from exc

    def describe(self) -> dict[str, str | None]:
        """Ollama version and this model's digest (what ``ollama list`` shows), for run.json."""
        if self._described is not None:
            return self._described
        version = self._call("/api/version", None).get("version")
        digest: str | None = None
        for entry in self._call("/api/tags", None).get("models", []):
            if entry.get("name") == self.model or entry.get("model") == self.model:
                digest = entry.get("digest")
        self.model_version = digest
        self._described = {
            "provider": "ollama",
            "ollama_version": version if isinstance(version, str) else None,
            "model_digest": digest if isinstance(digest, str) else None,
        }
        return self._described

    def next_turn(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ModelTurn:
        body = {
            "model": self.model,
            "stream": False,
            "messages": to_messages(system, messages),
            "tools": [_tool_spec(t) for t in tools],
            "options": {"temperature": self.temperature, "seed": self.seed},
        }
        data = self._call("/api/chat", body)
        message = data.get("message") if isinstance(data, dict) else None
        if not isinstance(message, dict):
            raise OllamaError("unexpected Ollama reply (no message)")
        calls: list[ToolCall] = []
        for i, raw_call in enumerate(message.get("tool_calls") or []):
            fn = raw_call.get("function") if isinstance(raw_call, dict) else None
            if not isinstance(fn, dict) or not isinstance(fn.get("name"), str):
                continue
            calls.append(
                ToolCall(fn["name"], _arguments(fn.get("arguments")), str(raw_call.get("id", i)))
            )
        text = message.get("content")
        return ModelTurn(
            text=None if calls else (text if isinstance(text, str) else ""),
            tool_calls=tuple(calls),
            raw=message,
        )
