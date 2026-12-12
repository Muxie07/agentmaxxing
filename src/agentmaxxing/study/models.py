"""Pick the chat adapter for a model name: Gemini API for gemini-*/gemma-*, else local Ollama."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..llm import DEFAULT_HOST, GeminiClient
from .agent import ChatModel
from .gemini_chat import GeminiChat
from .ollama_chat import OllamaChat

GEMINI_PREFIXES = ("gemini-", "gemma-")


def make_chat(
    model: str,
    *,
    seed: int = 0,
    env_file: str | Path = ".env",
    host: str = DEFAULT_HOST,
    timeout: float = 600.0,
) -> ChatModel:
    if model.startswith(GEMINI_PREFIXES):
        return GeminiChat(GeminiClient(model, env_file=env_file, seed=seed))
    return OllamaChat(model, host=host, seed=seed, timeout=timeout)


def run_metadata(chat: ChatModel) -> dict[str, Any]:
    """Provider facts to store in every run.json (model digest, Ollama version, temperature)."""
    if isinstance(chat, OllamaChat):
        return {
            **chat.describe(),
            "request_timeout_s": chat.timeout,
            "model_version": chat.model_version,
            "temperature": chat.temperature,
        }
    if isinstance(chat, GeminiChat):
        return {
            "provider": "gemini",
            "model_version": chat.client.model_version,
            "temperature": chat.client.temperature,
        }
    return {}
