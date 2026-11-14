"""The ChatGPT subscription adapter: native tools, validated structured output, served model."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from protoneo.core.errors import LoginRequired
from protoneo.llm import gateway_codex
from protoneo.llm.auth_store import AuthStore
from protoneo.llm.catalogs import load_codex_cli_models
from protoneo.llm.codex_oauth import CodexAuth
from protoneo.llm.gateway_codex import INVALID_OUTPUT, CodexGateway
from protoneo.llm.gateway_litellm import ServedModelMismatch
from protoneo.llm.types import ChatMessage, JsonSchemaFormat, LLMRequest, ToolCall, ToolDef

CATALOG = [{"id": "gpt-5.4", "display_name": "GPT-5.4", "context_length": 272000,
            "supported_reasoning_efforts": ["low", "medium", "high"]}]  # fmt: skip
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["score"],
    "properties": {"score": {"type": "integer"}},
}  # fmt: skip


def _gateway(home: Path, handler: Any, *, token_handler: Any = None) -> CodexGateway:
    auth = CodexAuth(AuthStore(home), transport=httpx.MockTransport(token_handler or handler))
    return CodexGateway(auth, catalog=lambda: CATALOG, transport=httpx.MockTransport(handler))


async def test_tool_call_round_trip_uses_native_function_items(
    tmp_path: Path, codex: Any
) -> None:
    codex.logged_in(tmp_path)
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        if len(sent) == 1:
            return codex.sse(*codex.tool_events("gpt-5.4", "ledger.query", {"kind": "claim"}))
        return codex.sse(*codex.text_events("gpt-5.4", "done"))

    gateway = _gateway(tmp_path, handler)
    tool = ToolDef(name="ledger.query", description="Query", parameters={"type": "object"})
    req = LLMRequest(
        model="codex/gpt-5.4", tools=[tool],
        messages=[ChatMessage(role="system", content="Be exact."),
                  ChatMessage(role="user", content="Look it up.")],
    )  # fmt: skip
    first = await gateway.generate(req)
    call = ToolCall(id="call_9", name="ledger.query", arguments={"kind": "claim"})
    assert first.tool_calls == [call]
    assert first.finish_reason == "tool_calls" and first.model_served == "codex/gpt-5.4"
    body = json.loads(sent[0].content)
    assert body["instructions"] == "Be exact." and body["store"] is False and body["stream"]
    assert body["tools"][0] == {"type": "function", "name": "ledger.query",
                                "description": "Query", "parameters": {"type": "object"},
                                "strict": False}  # fmt: skip
    assert sent[0].headers["chatgpt-account-id"] == "acct-1"

    follow = req.model_copy(update={"messages": [
        *req.messages, ChatMessage(role="assistant", tool_calls=first.tool_calls),
        ChatMessage(role="tool", content='{"rows": []}', tool_call_id="call_9"),
    ]})  # fmt: skip
    tokens: list[str] = []
    second = await gateway.generate(follow, on_token=tokens.append)
    assert second.content == "done" and "".join(tokens) == "done"
    items = json.loads(sent[1].content)["input"]
    assert items[1] == {"type": "function_call", "call_id": "call_9", "name": "ledger.query",
                        "arguments": '{"kind": "claim"}'}  # fmt: skip
    assert items[2] == {"type": "function_call_output", "call_id": "call_9",
                        "output": '{"rows": []}'}  # fmt: skip
    assert second.usage.prompt_tokens == 11 and second.usage.reasoning_tokens == 3


async def test_structured_output_is_sent_as_schema_and_validated(
    tmp_path: Path, codex: Any
) -> None:
    codex.logged_in(tmp_path)
    answers = iter(['{"score": 3}', '{"score": "high"}'])
    sent: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return codex.sse(*codex.text_events("gpt-5.4", next(answers)))

    gateway = _gateway(tmp_path, handler)
    fmt = JsonSchemaFormat(name="assess_output", json_schema=SCHEMA)
    req = LLMRequest(
        model="codex/gpt-5.4", response_format=fmt,
        messages=[ChatMessage(role="user", content="Score it.")],
    )  # fmt: skip
    good = await gateway.generate(req)
    assert good.finish_reason == "stop" and json.loads(good.content) == {"score": 3}
    assert sent[0]["text"]["format"] == {
        "type": "json_schema", "name": "assess_output", "schema": SCHEMA, "strict": True
    }
    bad = await gateway.generate(req)
    assert bad.finish_reason == INVALID_OUTPUT


async def test_reasoning_effort_maps_to_supported_levels(tmp_path: Path, codex: Any) -> None:
    codex.logged_in(tmp_path)
    efforts: list[Any] = []

    def handler(request: httpx.Request) -> httpx.Response:
        efforts.append(json.loads(request.content).get("reasoning"))
        return codex.sse(*codex.text_events("gpt-5.4", "ok"))

    gateway = _gateway(tmp_path, handler)
    base = LLMRequest(model="codex/gpt-5.4", messages=[ChatMessage(role="user", content="x")])
    for effort in (None, "none", "high", "xhigh"):
        inference = base.inference.model_copy(update={"reasoning_effort": effort})
        await gateway.generate(base.model_copy(update={"inference": inference}))
    assert efforts == [None, {"effort": "low"}, {"effort": "high"}, {"effort": "high"}]


async def test_served_model_integrity(tmp_path: Path, codex: Any) -> None:
    codex.logged_in(tmp_path)
    served = iter(["gpt-5.4-2026-03-05", "gpt-5.4-mini"])

    def handler(request: httpx.Request) -> httpx.Response:
        return codex.sse(*codex.text_events(next(served), "ok"))

    gateway = _gateway(tmp_path, handler)
    req = LLMRequest(model="codex/gpt-5.4", messages=[ChatMessage(role="user", content="x")])
    assert (await gateway.generate(req)).model_served == "codex/gpt-5.4"  # dated snapshot
    with pytest.raises(ServedModelMismatch):
        await gateway.generate(req)


async def test_expired_token_is_refreshed_once_and_401_retries(
    tmp_path: Path, codex: Any
) -> None:
    codex.logged_in(tmp_path, expires_in=10)  # inside the refresh margin
    refreshes: list[str] = []
    calls: list[str] = []

    def tokens(request: httpx.Request) -> httpx.Response:
        refreshes.append(request.content.decode())
        return httpx.Response(200, json=codex.token_response(n=len(refreshes)))

    def backend(request: httpx.Request) -> httpx.Response:
        calls.append(request.headers["authorization"])
        if len(calls) == 1:
            return httpx.Response(401, json={"detail": "expired"})
        return codex.sse(*codex.text_events("gpt-5.4", "ok"))

    gateway = _gateway(tmp_path, backend, token_handler=tokens)
    req = LLMRequest(model="codex/gpt-5.4", messages=[ChatMessage(role="user", content="x")])
    assert (await gateway.generate(req)).content == "ok"
    assert len(refreshes) == 2 and "grant_type=refresh_token" in refreshes[0]
    assert calls[0] != calls[1]


async def test_no_login_raises_login_required(tmp_path: Path, codex: Any) -> None:
    gateway = _gateway(tmp_path, lambda r: httpx.Response(500))
    req = LLMRequest(model="codex/gpt-5.4", messages=[ChatMessage(role="user", content="x")])
    with pytest.raises(LoginRequired):
        await gateway.generate(req)


def test_catalog_is_parsed_again_only_once_the_cache_file_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "models_cache.json"
    reads: list[Path] = []

    def load() -> list[dict[str, Any]]:
        reads.append(cache)
        return load_codex_cli_models(cache)

    monkeypatch.setattr(gateway_codex, "CODEX_MODELS_CACHE", cache)
    monkeypatch.setattr(gateway_codex, "load_codex_cli_models", load)
    cache.write_text(json.dumps({"models": [{"slug": "gpt-a", "context_window": 1000}]}))
    gateway = CodexGateway(CodexAuth(AuthStore(tmp_path)))
    for _ in range(3):
        assert gateway.capabilities("codex/gpt-a").max_context == 1000
    assert len(reads) == 1
    cache.write_text(json.dumps({"models": [{"slug": "gpt-a", "context_window": 64000}]}))
    assert gateway.capabilities("codex/gpt-a").max_context == 64000
    assert len(reads) == 2
