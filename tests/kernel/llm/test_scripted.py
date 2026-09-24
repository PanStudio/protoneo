"""ScriptedLLM: rule order, tool calls, streaming, errors and recording."""

from __future__ import annotations

import pytest

from protoneo.llm.gateway import LLMGateway
from protoneo.llm.testing import Rule, ScriptedLLM, UnscriptedRequest
from protoneo.llm.types import ChatMessage, LLMRequest, ModelInfo, ToolCall, ToolDef


def _req(text: str = "hello", model: str = "m1", **tags: str) -> LLMRequest:
    return LLMRequest(
        model=model, messages=[ChatMessage(role="user", content=text)], tags=tags
    )


async def test_first_matching_rule_wins_and_times_expire(scripted_llm: ScriptedLLM) -> None:
    scripted_llm.add(
        Rule(tags={"participant_id": "p1"}, contains="retry", error=TimeoutError, times=1),
        Rule(tags={"participant_id": "p1"}, contains="retry", content="second"),
        Rule(tags={"participant_id": "p1"}, content="p1 generic"),
        Rule(when=lambda r: r.model == "m2", content={"b": 2, "a": 1}),
    )
    with pytest.raises(TimeoutError):
        await scripted_llm.generate(_req("please retry", participant_id="p1"))
    assert (await scripted_llm.generate(_req("retry", participant_id="p1"))).content == "second"
    other = await scripted_llm.generate(_req("other", participant_id="p1"))
    assert other.content == "p1 generic"
    assert (await scripted_llm.generate(_req(model="m2"))).content == '{"a": 1, "b": 2}'
    with pytest.raises(UnscriptedRequest):
        await scripted_llm.generate(_req(participant_id="p9"))


async def test_callable_content_and_default() -> None:
    llm = ScriptedLLM(
        [Rule(tags={"turn": "t1"}, content=lambda r: r.messages[-1].content.upper())],
        default=lambda r: {"echo": r.model},
    )
    assert (await llm.generate(_req("shout", turn="t1"))).content == "SHOUT"
    assert (await llm.generate(_req(model="x"))).content == '{"echo": "x"}'


async def test_tool_call_then_answer() -> None:
    call = ToolCall(id="c1", name="source.search", arguments={"query": "latency"})
    llm = ScriptedLLM(
        [
            Rule(when=lambda r: r.messages[-1].role == "tool", content="final"),
            Rule(tool_calls=[call]),
        ]
    )
    tools = [ToolDef(name="source.search", parameters={"type": "object"})]
    first = await llm.generate(_req().model_copy(update={"tools": tools}))
    assert first.tool_calls == [call] and first.finish_reason == "tool_calls"
    followup = LLMRequest(
        model="m1",
        messages=[
            ChatMessage(role="user", content="hello"),
            ChatMessage(role="assistant", tool_calls=[call]),
            ChatMessage(role="tool", content="span s:1", tool_call_id="c1"),
        ],
    )
    second = await llm.generate(followup)
    assert second.content == "final" and second.tool_calls == []
    assert second.finish_reason == "stop"


async def test_streaming_delivers_chunks_in_order() -> None:
    llm = ScriptedLLM([Rule(content="abcdefghij", chunks=3)])
    tokens: list[str] = []
    result = await llm.generate(_req(), on_token=tokens.append)
    assert tokens == ["abcd", "efg", "hij"]
    assert "".join(tokens) == result.content


async def test_error_injection_and_served_model_override() -> None:
    llm = ScriptedLLM(
        [
            Rule(tags={"k": "boom"}, error=RuntimeError("down")),
            Rule(model_served="other-model"),
        ]
    )
    with pytest.raises(RuntimeError, match="down"):
        await llm.generate(_req(k="boom"))
    assert (await llm.generate(_req(model="asked"))).model_served == "other-model"
    assert len(llm.calls) == 2


async def test_records_requests_and_counts_by_tags() -> None:
    llm = ScriptedLLM([Rule(content="ok")])
    for pid in ("p1", "p1", "p2"):
        await llm.generate(_req(run_id="r1", participant_id=pid))
    assert [c.tags["participant_id"] for c in llm.calls] == ["p1", "p1", "p2"]
    assert llm.count(participant_id="p1") == 2
    assert llm.count(run_id="r1") == 3
    assert llm.calls_matching(participant_id="p2")[0].messages[0].content == "hello"
    result = await llm.generate(_req("x" * 40))
    assert result.model_served == "m1"
    assert result.usage.prompt_tokens == 10 and result.usage.total_tokens == 10


def test_capabilities_default_and_override() -> None:
    small = ModelInfo(model_id="small", provider="scripted", max_context=8192)
    llm = ScriptedLLM(models={"small": small})
    assert isinstance(llm, LLMGateway)
    info = llm.capabilities("any")
    assert info.tool_calling and info.json_schema and info.context_window == 131072
    assert (info.family, info.locality) == ("other", "local")
    assert not llm.capabilities("small").tool_calling
    assert llm.capabilities("small").locality == "cloud"
