"""The Claude SDK adapter: one turn with no tools, served-model passthrough.
Their cached login and catalog never keep a page waiting on a CLI once answered."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest
from claude_agent_sdk import AssistantMessage, ProcessError, ResultMessage, TextBlock, ToolUseBlock

from protoneo.core.errors import GatewayUnavailable, LoginRequired, ValidationFailed
from protoneo.llm.gateway_claude_sdk import ClaudeSdkGateway
from protoneo.llm.gateway_litellm import ServedModelMismatch
from protoneo.llm.sdk_common import Expiring
from protoneo.llm.types import ChatMessage, LLMRequest, ModelTier, ToolDef

MESSAGES = [ChatMessage(role="system", content="S"), ChatMessage(role="user", content="U")]


def _result(text: str = "ok", **kw: Any) -> ResultMessage:
    return ResultMessage(
        subtype="success", duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1,
        session_id="s", stop_reason="end_turn", result=text,
        usage={"input_tokens": 2, "cache_read_input_tokens": 5, "output_tokens": 3}, **kw,
    )  # fmt: skip


def _fake_query(*stream: Any) -> tuple[Any, list[Any]]:
    seen: list[Any] = []

    async def query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        seen.append((prompt, options))
        for item in stream:
            yield item

    return query, seen


@pytest.fixture(autouse=True)
def _claude_on_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "protoneo.llm.gateway_claude_sdk.shutil.which", lambda _: "/usr/bin/claude"
    )


def _assistant(model: str, error: str | None = None) -> AssistantMessage:
    return AssistantMessage(content=[TextBlock("ok")], model=model, error=error)  # type: ignore[arg-type]


async def test_claude_call_is_one_turn_without_tools_or_ambient_config() -> None:
    query, seen = _fake_query(_assistant("claude-sonnet-5-5"), _result())
    gateway = ClaudeSdkGateway(query_fn=query)
    result = await gateway.generate(LLMRequest(model="claude/claude-sonnet-5-5", messages=MESSAGES))
    prompt, options = seen[0]
    assert prompt == "U" and options.system_prompt == "S"
    assert options.tools == [] and options.allowed_tools == [] and options.max_turns == 1
    assert options.setting_sources == [] and options.mcp_servers == {}
    assert options.strict_mcp_config is True and options.env["ANTHROPIC_API_KEY"] == ""
    assert result.model_served == "claude/claude-sonnet-5-5" and result.usage.prompt_tokens == 7


async def test_claude_reports_no_native_tools_and_is_a_cloud_subscription() -> None:
    info = ClaudeSdkGateway().capabilities("claude/claude-sonnet-5-5")
    assert not info.tool_calling and info.locality == "cloud"
    assert info.tier is ModelTier.SUBSCRIPTION and info.family == "claude"
    with pytest.raises(ValidationFailed):
        await ClaudeSdkGateway().generate(
            LLMRequest(model="claude/x", messages=MESSAGES, tools=[ToolDef(name="t")])
        )


async def test_claude_rejects_a_substitute_model() -> None:
    query, _ = _fake_query(_assistant("claude-haiku-5-5"), _result())
    with pytest.raises(ServedModelMismatch):
        await ClaudeSdkGateway(query_fn=query).generate(
            LLMRequest(model="claude/claude-opus-5-5", messages=MESSAGES)
        )


async def test_claude_reply_the_cli_wrote_itself_is_not_an_answer() -> None:
    query, _ = _fake_query(_assistant("<synthetic>"), _result("/compact isn't available"))
    with pytest.raises(GatewayUnavailable):
        await ClaudeSdkGateway(query_fn=query).generate(
            LLMRequest(model="claude/claude-opus-5-5", messages=MESSAGES)
        )


async def test_claude_missing_login_names_the_command() -> None:
    query, _ = _fake_query(_assistant("<synthetic>", "authentication_failed"), _result())
    with pytest.raises(LoginRequired, match="claude auth login"):
        await ClaudeSdkGateway(query_fn=query).generate(
            LLMRequest(model="claude/claude-opus-5-5", messages=MESSAGES)
        )


async def test_claude_rejected_structured_arguments_reach_the_kernel_as_raw_text() -> None:
    answer = AssistantMessage(
        content=[ToolUseBlock(id="t", name="StructuredOutput", input={"extra": 1})],
        model="claude-opus-5-5",
    )
    capped = ResultMessage(
        subtype="error_max_turns", duration_ms=1, duration_api_ms=1, is_error=True, num_turns=2,
        session_id="s", usage={"input_tokens": 1, "output_tokens": 1},
    )  # fmt: skip

    async def query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        yield answer
        yield capped
        raise ProcessError("exit", exit_code=1)

    result = await ClaudeSdkGateway(query_fn=query).generate(
        LLMRequest(model="claude/claude-opus-5-5", messages=MESSAGES)
    )
    assert result.content == '{"extra": 1}' and result.model_served == "claude/claude-opus-5-5"


async def test_claude_plain_text_at_the_turn_limit_reaches_the_kernel_as_raw_text() -> None:
    capped = ResultMessage(
        subtype="error_max_turns", duration_ms=1, duration_api_ms=1, is_error=True, num_turns=2,
        session_id="s", usage={"input_tokens": 1, "output_tokens": 1},
    )  # fmt: skip

    async def query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        yield _assistant("claude-opus-5-5")
        yield capped
        raise ProcessError("exit", exit_code=1)

    result = await ClaudeSdkGateway(query_fn=query).generate(
        LLMRequest(model="claude/claude-opus-5-5", messages=MESSAGES)
    )
    assert result.content == "ok"
async def test_an_old_answer_is_served_at_once_while_a_shared_reload_runs() -> None:
    loads: list[int] = []
    gate = asyncio.Event()

    async def load() -> str:
        loads.append(len(loads))
        if len(loads) > 1:
            await gate.wait()
        return f"v{len(loads)}"

    cache = Expiring(0.0, load)
    assert await asyncio.wait_for(asyncio.gather(cache.get(), cache.get()), 1) == ["v1", "v1"]
    assert loads == [0]
    # Past its age the answer still comes back at once; one reload runs behind it.
    assert await asyncio.wait_for(cache.get(), 1) == "v1"
    await asyncio.sleep(0)
    assert await asyncio.wait_for(cache.get(), 1) == "v1"
    assert loads == [0, 1]
    gate.set()
    async with asyncio.timeout(1):
        while cache.peek() != "v2":
            await asyncio.sleep(0)
    assert await cache.get(fresh=True) == "v3"
