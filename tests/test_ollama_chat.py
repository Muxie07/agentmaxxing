"""Ollama tool-calling adapter: request shape, parsing, replay, errors. No network."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from agentmaxxing.keys import generate, load_private
from agentmaxxing.llm import OllamaError
from agentmaxxing.study.agent import TOOL_SPECS, Task, run_task
from agentmaxxing.study.faults import Fault
from agentmaxxing.study.models import make_chat, run_metadata
from agentmaxxing.study.ollama_chat import OllamaChat, to_messages


class Resp:
    def __init__(self, payload: Any) -> None:
        self._data = json.dumps(payload).encode()

    def __enter__(self) -> io.BytesIO:
        return io.BytesIO(self._data)

    def __exit__(self, *exc: object) -> None:
        return None


class FakeOpener:
    """Returns queued payloads in order; an (int, str) tuple queues an HTTP error."""

    def __init__(self, queue: list[Any]) -> None:
        self.queue = queue
        self.requests: list[urllib.request.Request] = []

    def __call__(self, request: urllib.request.Request, timeout: float) -> Any:
        self.requests.append(request)
        item = self.queue.pop(0)
        if isinstance(item, tuple):
            status, body = item
            raise urllib.error.HTTPError(
                request.full_url, status, "err", Message(), io.BytesIO(body.encode())
            )
        return Resp(item)

    def body(self, i: int = 0) -> dict[str, Any]:
        data = self.requests[i].data
        assert isinstance(data, bytes)
        parsed: dict[str, Any] = json.loads(data)
        return parsed


def chat_with(queue: list[Any]) -> tuple[OllamaChat, FakeOpener]:
    opener = FakeOpener(queue)
    return OllamaChat("qwen2.5:7b", seed=7, opener=opener), opener


def test_request_has_tools_options_and_no_streaming() -> None:
    chat, opener = chat_with([{"message": {"role": "assistant", "content": "hi"}}])
    chat.next_turn("be brief", [{"role": "user", "content": "go"}], TOOL_SPECS)
    body = opener.body()
    assert body["model"] == "qwen2.5:7b"
    assert body["stream"] is False
    assert body["options"] == {"temperature": 0.0, "seed": 7}
    assert body["messages"][0] == {"role": "system", "content": "be brief"}
    assert body["messages"][1] == {"role": "user", "content": "go"}
    names = [t["function"]["name"] for t in body["tools"]]
    assert names == [s["name"] for s in TOOL_SPECS]
    first = body["tools"][0]
    assert first["type"] == "function"
    assert set(first["function"]) == {"name", "description", "parameters"}
    assert opener.requests[0].full_url.endswith("/api/chat")


def test_tool_calls_are_mapped_and_text_is_dropped() -> None:
    message = {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {"function": {"name": "calculator", "arguments": {"expression": "2+2"}}},
            {"id": "abc", "function": {"name": "search", "arguments": '{"query": "x"}'}},
            {"function": {"name": "read_file", "arguments": "not json"}},
            {"function": {"arguments": {}}},  # no name: skipped
        ],
    }
    chat, _ = chat_with([{"message": message}])
    turn = chat.next_turn("s", [{"role": "user", "content": "go"}], TOOL_SPECS)
    assert turn.text is None
    assert [(c.name, c.args, c.call_id) for c in turn.tool_calls] == [
        ("calculator", {"expression": "2+2"}, "0"),
        ("search", {"query": "x"}, "abc"),
        ("read_file", {}, "2"),
    ]
    assert turn.raw == message


def test_plain_answer_has_text_and_no_calls() -> None:
    chat, _ = chat_with([{"message": {"role": "assistant", "content": "The answer is 4."}}])
    turn = chat.next_turn("s", [{"role": "user", "content": "go"}], TOOL_SPECS)
    assert turn.text == "The answer is 4."
    assert turn.tool_calls == ()


def test_tool_results_are_sent_back_with_tool_name_and_json_content() -> None:
    raw = {
        "role": "assistant",
        "content": "",
        "tool_calls": [{"function": {"name": "db_query", "arguments": {"sql": "x"}}}],
    }
    messages = [
        {"role": "user", "content": "go"},
        {
            "role": "assistant",
            "tool_calls": [{"id": "0", "name": "db_query", "args": {}}],
            "raw": raw,
        },
        {"role": "tool", "id": "0", "name": "db_query", "content": {"rows": [{"n": 5}]}},
        {"role": "tool", "id": "1", "name": "search", "content": "plain text"},
    ]
    out = to_messages("sys", messages)
    assert out[2] == raw  # replayed verbatim, not rebuilt
    assert out[3] == {"role": "tool", "content": '{"rows": [{"n": 5}]}', "tool_name": "db_query"}
    assert out[4] == {"role": "tool", "content": "plain text", "tool_name": "search"}
    assert out[2] is not raw  # a copy, so later edits cannot change the history


def test_assistant_turn_without_raw_is_rebuilt_from_tool_calls() -> None:
    messages = [
        {"role": "user", "content": "go"},
        {
            "role": "assistant",
            "tool_calls": [{"id": "0", "name": "search", "args": {"query": "q"}}],
        },
        {"role": "assistant", "content": "done"},
    ]
    out = to_messages("sys", messages)
    assert out[2]["tool_calls"] == [{"function": {"name": "search", "arguments": {"query": "q"}}}]
    assert out[3] == {"role": "assistant", "content": "done"}


def test_http_error_becomes_ollama_error_with_the_server_message() -> None:
    chat, _ = chat_with([(500, '{"error":"model requires more system memory"}')])
    with pytest.raises(OllamaError, match="more system memory"):
        chat.next_turn("s", [{"role": "user", "content": "go"}], TOOL_SPECS)


def test_malformed_reply_is_an_error() -> None:
    chat, _ = chat_with([{"no_message": 1}])
    with pytest.raises(OllamaError):
        chat.next_turn("s", [{"role": "user", "content": "go"}], TOOL_SPECS)


def test_describe_reads_version_and_digest_once() -> None:
    chat, opener = chat_with(
        [
            {"version": "0.6.5"},
            {
                "models": [
                    {"name": "other:1b", "digest": "zzz"},
                    {"name": "qwen2.5:7b", "digest": "845dbda0ea48"},
                ]
            },
        ]
    )
    info = chat.describe()
    assert info == {"provider": "ollama", "ollama_version": "0.6.5", "model_digest": "845dbda0ea48"}
    assert chat.model_version == "845dbda0ea48"
    assert chat.describe() is info  # cached: no further requests
    assert len(opener.requests) == 2
    assert opener.requests[0].get_method() == "GET"


def test_factory_routes_by_model_name(tmp_path: Path) -> None:
    from agentmaxxing.study.gemini_chat import GeminiChat

    assert isinstance(make_chat("qwen2.5:7b"), OllamaChat)
    assert isinstance(make_chat("llama3.1:8b"), OllamaChat)
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=test-key-not-real\n", encoding="utf-8")
    assert isinstance(make_chat("gemini-3.5-flash", env_file=env), GeminiChat)
    assert isinstance(make_chat("gemma-4-31b-it", env_file=env), GeminiChat)


def test_run_metadata_for_ollama_has_digest_and_version() -> None:
    chat, _ = chat_with(
        [{"version": "0.6.5"}, {"models": [{"name": "qwen2.5:7b", "digest": "d1"}]}]
    )
    meta = run_metadata(chat)
    assert meta["ollama_version"] == "0.6.5"
    assert meta["model_digest"] == "d1"
    assert meta["model_version"] == "d1"
    assert meta["temperature"] == 0.0


def test_agent_loop_runs_end_to_end_against_the_fake_server(tmp_path: Path) -> None:
    priv, _ = generate(tmp_path / "k")
    call = {
        "message": {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"function": {"name": "calculator", "arguments": {"expression": "6*7"}}}
            ],
        }
    }
    final = {"message": {"role": "assistant", "content": "It is 42."}}
    chat, opener = chat_with([call, final])
    task = Task("t1", "calculator", "What is 6*7?", "42")
    log = tmp_path / "receipts.jsonl"
    result = run_task(chat, task, Fault.NONE, log, load_private(priv))
    assert result.stopped == "answer" and result.answer == "It is 42."
    assert result.tool_calls == 1
    receipts = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines()]
    assert [(r["tool"], r["status"]) for r in receipts] == [("calculator", "ok")]
    # the second request carried the tool result back with its tool_name
    second = opener.body(1)["messages"]
    assert second[-1]["role"] == "tool" and second[-1]["tool_name"] == "calculator"
    assert "42" in second[-1]["content"]
