"""LiteLLMGateway with litellm.acompletion monkeypatched: no network."""

from __future__ import annotations

from collections.abc import AsyncIterator
from types import SimpleNamespace as NS
from typing import Any

import litellm
import pytest

from protoneo.core.spec import InferenceParams
from protoneo.llm.gateway import LLMGateway
from protoneo.llm.gateway_discovery import info_from_model_info, overlay
from protoneo.llm.gateway_litellm import LiteLLMGateway, ServedModelMismatch
from protoneo.llm.model_identity import classify_locality, model_family, served_model_matches
from protoneo.llm.policies import PhasePolicyLabel, policy_for_label, policy_for_phase
from protoneo.llm.types import (
    ChatMessage,
    JsonSchemaFormat,
    LLMRequest,
    ModelCapability,
    ModelInfo,
    ToolDef,
)

ROUTE = "node/model-a@q5"
TOOL = ToolDef(name="lookup", description="Find a thing", parameters={"type": "object"})
SCHEMA = JsonSchemaFormat(name="answer", json_schema={"type": "object"})


def _gateway(*caps: ModelCapability) -> LiteLLMGateway:
    info = ModelInfo(model_id=ROUTE, provider="node", capabilities=set(caps), locality="lan")
    return LiteLLMGateway.for_openai_compatible(
        "http://192.168.1.10:4000/v1", "k", model_info={ROUTE: info}, retry_delay_s=0
    )


def _req(**fields: Any) -> LLMRequest:
    return LLMRequest(model=ROUTE, messages=[ChatMessage(role="user", content="hi")], **fields)


def _call(name: str, args: str, id_: str | None = "c1", index: int = 0) -> NS:
    return NS(index=index, id=id_, function=NS(name=name, arguments=args))


def _response(model: str = ROUTE, content: str = "", calls: list[NS] | None = None) -> NS:
    details = NS(reasoning_tokens=0)
    usage = NS(prompt_tokens=5, completion_tokens=3, completion_tokens_details=details)
    message = NS(content=content, tool_calls=calls)
    return NS(model=model, choices=[NS(message=message, finish_reason="tool_calls")], usage=usage)


class _Stream:
    def __init__(self, chunks: list[NS]) -> None:
        self.chunks = chunks

    async def __aiter__(self) -> AsyncIterator[NS]:
        for chunk in self.chunks:
            yield chunk


def _chunk(model: str = ROUTE, content: str | None = None, calls: list[NS] | None = None,
           reasoning: str | None = None, finish: str | None = None) -> NS:
    delta = NS(content=content, tool_calls=calls, reasoning_content=reasoning)
    return NS(model=model, choices=[NS(delta=delta, finish_reason=finish)], usage=None)


class _Fake:
    """Records acompletion kwargs and replays queued replies or exceptions."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.replies: list[Any] = []

    def __getitem__(self, index: int) -> dict[str, Any]:
        return self.sent[index]

    async def __call__(self, **kwargs: Any) -> Any:
        self.sent.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> _Fake:
    fake = _Fake()
    monkeypatch.setattr(litellm, "acompletion", fake)
    return fake


def _queue(calls: _Fake, *replies: Any) -> None:
    calls.replies.extend(replies)


async def test_tools_pass_through_and_calls_parse(calls: _Fake) -> None:
    gw = _gateway(ModelCapability.FUNCTION_CALLING)
    assert isinstance(gw, LLMGateway)
    _queue(calls, _response(calls=[_call("lookup", '{"q": 1}'), _call("lookup", "{bad", "c2")]))
    result = await gw.generate(_req(tools=[TOOL], tool_choice="required", seed=7))
    sent = calls[0]
    assert sent["model"] == f"openai/{ROUTE}" and sent["seed"] == 7
    assert sent["tools"] == [{"type": "function", "function": TOOL.model_dump()}]
    assert sent["tool_choice"] == "required"
    assert sent["extra_body"]["reasoning_effort"] == "none"
    assert sent["extra_body"]["chat_template_kwargs"] == {"enable_thinking": False}
    assert [(c.id, c.name, c.arguments) for c in result.tool_calls] == [
        ("c1", "lookup", {"q": 1}),
        ("c2", "lookup", {"__raw__": "{bad"}),
    ]
    assert result.finish_reason == "tool_calls" and result.usage.prompt_tokens == 5


async def test_streaming_accumulates_tool_deltas_and_skips_reasoning(
    calls: _Fake,
) -> None:
    gw = _gateway(ModelCapability.FUNCTION_CALLING)
    _queue(calls, _Stream([
        _chunk(reasoning="thinking..."),
        _chunk(content="<think>x</think>Hel"),
        _chunk(content="lo"),
        _chunk(calls=[_call("lookup", '{"q"')]),
        _chunk(calls=[_call("", ': "a"}', id_=None)]),
        _chunk(calls=[_call("other", "{}", "c9", index=1)], finish="tool_calls"),
    ]))
    tokens: list[str] = []
    result = await gw.generate(_req(tools=[TOOL]), on_token=tokens.append)
    assert calls[0]["stream"] is True and "tools" in calls[0]
    assert tokens == ["<think>x</think>Hel", "lo"]
    assert result.content == "Hello"
    assert [(c.id, c.name, c.arguments) for c in result.tool_calls] == [
        ("c1", "lookup", {"q": "a"}),
        ("c9", "other", {}),
    ]
    assert result.finish_reason == "tool_calls"


async def test_response_format_only_for_json_schema_models(calls: _Fake) -> None:
    _queue(calls, _response(content="{}"), _response(content="{}"))
    await _gateway().generate(_req(response_format=SCHEMA))
    await _gateway(ModelCapability.STRUCTURED_OUTPUT).generate(_req(response_format=SCHEMA))
    assert "response_format" not in calls[0]
    assert calls[1]["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "answer", "schema": {"type": "object"}, "strict": True},
    }


async def test_served_model_mismatch_raises(calls: _Fake) -> None:
    gw = _gateway()
    _queue(
        calls,
        _response(model="openai/node/model-a@q5", content="ok"),
        _response(model="node/model-a@q4", content="wrong quant"),
        _Stream([_chunk(model="other-model", content="leak")]),
    )
    assert (await gw.generate(_req())).content == "ok"
    with pytest.raises(ServedModelMismatch):
        await gw.generate(_req())
    tokens: list[str] = []
    with pytest.raises(ValueError, match="served model 'other-model'"):
        await gw.generate(_req(), on_token=tokens.append)
    assert tokens == []


async def test_thinking_on_and_transient_retry(calls: _Fake) -> None:
    gw = _gateway()
    flaky = litellm.exceptions.APIConnectionError("reset", "openai", ROUTE)
    _queue(calls, flaky, _response(content="ok"))
    inference = InferenceParams(reasoning_effort="medium", extra_body={"top_k": 20})
    assert (await gw.generate(_req(inference=inference))).content == "ok"
    assert len(calls.sent) == 2
    assert calls[1]["extra_body"] == {
        "top_k": 20,
        "reasoning_effort": "medium",
        "chat_template_kwargs": {"enable_thinking": True},
    }


@pytest.mark.parametrize(
    ("url", "locality"),
    [
        ("http://127.0.0.1:1234/v1", "local"),
        ("http://localhost:8080", "local"),
        ("http://192.168.1.140:4000/v1", "lan"),
        ("http://10.2.3.4/v1", "lan"),
        ("https://api.openai.com/v1", "cloud"),
        (None, "cloud"),
    ],
)
def test_locality(url: str | None, locality: str) -> None:
    assert classify_locality(url) == locality


def test_family_table_and_served_names() -> None:
    assert model_family("gpu/nvidia-nemotron-3.5-lightning-30b-a3b") == "nemotron"
    assert model_family("edge/ornith1.5-35b-moe") == "qwen"
    assert model_family("gpu/qwopus3.8-27b-flash@q5_k_m") == "qwen"
    assert model_family("laptop/Gemma-4-26B-A4B-it-MTP-GGUF") == "gemma"
    assert model_family("x/delphi-7b") == "other"
    assert model_family("x/delphi-7b", {"x/delphi-7b": "llama"}) == "llama"
    assert served_model_matches("gpu/m@q5", "m@q5")
    assert not served_model_matches("gpu/m@q5", "m@q5-long")


def test_discovery_entry_and_explicit_overlay() -> None:
    entry = {
        "model_name": "edge/ornith1.5-35b-moe",
        "litellm_params": {"api_base": "http://192.168.1.141:8080/v1"},
        "model_info": {"max_input_tokens": 1000, "supports_function_calling": True},
    }
    info = info_from_model_info(entry)
    assert info is not None and info.locality == "lan" and info.family == "qwen"
    assert info.tool_calling and not info.json_schema and info.context_window == 1000
    hosted = info_from_model_info({**entry, "litellm_params": {}})
    assert hosted is not None and hosted.locality == "cloud"
    explicit = ModelInfo(model_id=info.model_id, provider="edge", max_context=500)
    merged = overlay(info, explicit)
    assert merged.context_window == 500 and merged.tool_calling and merged.locality == "lan"


def test_policy_labels_are_generic_with_legacy_aliases() -> None:
    assert {label.value for label in PhasePolicyLabel} == {
        "fast_structured", "vision_extract", "deep_reasoning", "synthesis", "tool_using"
    }
    deep = policy_for_label("deep_review")
    assert deep is not None and deep.label is PhasePolicyLabel.DEEP_REASONING
    synth = policy_for_label("meta_synthesis")
    assert synth is not None and synth.label is PhasePolicyLabel.SYNTHESIS
    assert policy_for_phase("pc_chair").label is PhasePolicyLabel.SYNTHESIS
    assert policy_for_label("unknown") is None
