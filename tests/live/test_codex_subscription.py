"""The ChatGPT subscription adapter against the real Codex backend.

Skipped unless a login exists at ``$PROTONEO_HOME/auth/openai_codex.json``
(log in from the Settings page). One tiny native tool call and one
structured call; ``PROTONEO_CODEX_MODEL`` picks the model (default gpt-5.4).
"""

from __future__ import annotations

import json
import os
import time

import pytest

from protoneo.core.spec import InferenceParams
from protoneo.llm.auth_store import AuthStore
from protoneo.llm.codex_oauth import CODEX_PROVIDER, CodexAuth
from protoneo.llm.gateway_codex import CodexGateway
from protoneo.llm.types import ChatMessage, JsonSchemaFormat, LLMRequest, ToolDef
from protoneo.store.paths import protoneo_home

HOME = protoneo_home()
MODEL = "codex/" + os.environ.get("PROTONEO_CODEX_MODEL", "gpt-5.4")
LOW = InferenceParams(reasoning_effort="low", max_tokens=512)
TOOL = ToolDef(
    name="get_weather", description="Current weather for a city.",
    parameters={"type": "object", "properties": {"city": {"type": "string"}},
                "required": ["city"]},
)  # fmt: skip
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["answer", "confidence"],
    "properties": {"answer": {"type": "integer"}, "confidence": {"type": "number"}},
}  # fmt: skip

pytestmark = pytest.mark.skipif(
    not (HOME / "auth" / f"{CODEX_PROVIDER}.json").is_file(),
    reason="no ChatGPT subscription login in $PROTONEO_HOME/auth",
)


def _gateway() -> CodexGateway:
    return CodexGateway(CodexAuth(AuthStore(HOME)))


async def test_codex_native_tool_call() -> None:
    started = time.monotonic()
    req = LLMRequest(
        model=MODEL, tools=[TOOL], tool_choice="required", inference=LOW,
        messages=[ChatMessage(role="system", content="Use tools when they help."),
                  ChatMessage(role="user", content="What is the weather in Chicago?")],
    )  # fmt: skip
    result = await _gateway().generate(req)
    print(f"{MODEL} tool call in {time.monotonic() - started:.1f}s: {result.tool_calls}")
    assert result.tool_calls and result.tool_calls[0].name == "get_weather"
    assert "chicago" in json.dumps(result.tool_calls[0].arguments).lower()


async def test_codex_structured_output_validates() -> None:
    started = time.monotonic()
    tokens: list[str] = []
    req = LLMRequest(
        model=MODEL, inference=LOW,
        response_format=JsonSchemaFormat(name="sum_output", json_schema=SCHEMA),
        messages=[ChatMessage(role="user", content="What is 17 + 25? Give your confidence.")],
    )  # fmt: skip
    result = await _gateway().generate(req, on_token=tokens.append)
    print(f"{MODEL} structured in {time.monotonic() - started:.1f}s: {result.content} "
          f"usage={result.usage.model_dump()}")  # fmt: skip
    assert result.finish_reason == "stop" and json.loads(result.content)["answer"] == 42
    assert "".join(tokens) == result.content and result.model_served == MODEL
