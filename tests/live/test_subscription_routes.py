"""The Claude subscription route against the real service.

One tiny structured call per route. Skipped when the machine has no such
login. ``PROTONEO_CLAUDE_MODEL`` picks the model.
"""

from __future__ import annotations

import json
import os
import time

import pytest

from protoneo.llm.gateway_claude_sdk import ClaudeSdkGateway
from protoneo.llm.types import ChatMessage, JsonSchemaFormat, LLMRequest

pytestmark = pytest.mark.live

CLAUDE = os.environ.get("PROTONEO_CLAUDE_MODEL", "claude-haiku-5-5")
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["answer"],
    "properties": {"answer": {"type": "integer"}},
}  # fmt: skip


def _request(route: str) -> LLMRequest:
    return LLMRequest(
        model=route,
        response_format=JsonSchemaFormat(name="sum_output", json_schema=SCHEMA),
        messages=[ChatMessage(role="system", content="Answer in the requested format."),
                  ChatMessage(role="user", content="What is 17 + 25?")],
    )  # fmt: skip


async def _check(gateway: ClaudeSdkGateway, route: str) -> None:
    if not (await gateway.status()).logged_in:
        pytest.skip(f"no login for {route}; run `{gateway.login_command}`")
    tokens: list[str] = []
    started = time.monotonic()
    result = await gateway.generate(_request(route), on_token=tokens.append)
    print(f"{route} served={result.model_served} {time.monotonic() - started:.1f}s "
          f"content={result.content} usage={result.usage.model_dump()}")  # fmt: skip
    assert json.loads(result.content) == {"answer": 42}
    assert result.model_served == route and tokens
    assert result.usage.total_tokens > 0 and result.latency_ms > 0


async def test_claude_route_structured_call() -> None:
    await _check(ClaudeSdkGateway(), f"claude/{CLAUDE}")

