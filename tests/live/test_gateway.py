"""LiteLLMGateway against the live gateway, for every model in the active lineup.

The lineup file names private infrastructure, so it stays outside the repo
(D-24). Models are called in lineup role order so that a single-resident node
swaps at most once.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
import yaml

from protoneo.core.spec import InferenceParams
from protoneo.llm.gateway_litellm import LiteLLMGateway
from protoneo.llm.types import (
    ChatMessage,
    JsonSchemaFormat,
    LLMRequest,
    ModelCapability,
    ModelInfo,
    ToolDef,
)

OFF = InferenceParams(max_tokens=512)
TOOL = ToolDef(
    name="get_weather",
    description="Current weather for a city.",
    parameters={
        "type": "object",
        "properties": {"city": {"type": "string"}},
        "required": ["city"],
    },
)
SCHEMA = JsonSchemaFormat(
    name="verdict",
    json_schema={
        "type": "object",
        "properties": {
            "prime": {"type": "boolean"},
            "reason": {"type": "string"},
        },
        "required": ["prime", "reason"],
        "additionalProperties": False,
    },
)
_CAPS = {
    "tools": ModelCapability.FUNCTION_CALLING,
    "json_schema": ModelCapability.STRUCTURED_OUTPUT,
    "vision": ModelCapability.VISION,
}


@dataclass
class Outcome:
    route: str
    served: set[str] = field(default_factory=set)
    reasoning_off: int = -1
    completion_off: int = -1
    tools: bool = False
    tools_stream: bool = False
    json_schema: bool = False
    seconds: float = 0.0
    errors: list[str] = field(default_factory=list)


def _lineup() -> dict[str, Any]:
    name = os.environ.get("PROTONEO_LINEUP")
    home = Path(os.environ.get("PROTONEO_HOME", "~/.protoneo")).expanduser()
    path = home / "lineups" / f"{name}.yaml"
    if not name or not path.is_file():
        pytest.skip(f"no lineup file at {path}")
    data: dict[str, Any] = yaml.safe_load(path.read_text())
    return data


def _role_order(lineup: dict[str, Any]) -> list[str]:
    """Model keys in the order roles name them: panel before synthesis."""
    order: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, str) and value in lineup["models"] and value not in order:
            order.append(value)

    walk(lineup["roles"])
    return order


def _declared(model: dict[str, Any]) -> ModelInfo:
    caps = {cap for key, cap in _CAPS.items() if model.get("capabilities", {}).get(key)}
    return ModelInfo(
        model_id=model["route"],
        provider=model["node"],
        family=model["family"],
        max_context=model["context_window"],
        capabilities=caps | {ModelCapability.STREAMING},
    )


def _req(route: str, text: str, **fields: Any) -> LLMRequest:
    return LLMRequest(
        model=route, messages=[ChatMessage(role="user", content=text)], inference=OFF, **fields
    )


async def _exercise(gw: LiteLLMGateway, route: str) -> Outcome:
    out = Outcome(route)
    started = time.monotonic()
    plain = await gw.generate(_req(route, "Reply with the single word: ready."))
    out.served.add(plain.model_served)
    out.reasoning_off = plain.usage.reasoning_tokens
    # Backends that do not report reasoning tokens still count them as completion.
    out.completion_off = plain.usage.completion_tokens
    if not plain.content.strip():
        out.errors.append("empty content with thinking off")
    ask = "What is the weather in Paris right now? Use the get_weather tool."
    called = await gw.generate(_req(route, ask, tools=[TOOL], tool_choice="required"))
    out.served.add(called.model_served)
    out.tools = [(c.name, c.arguments.get("city")) for c in called.tool_calls] == [
        ("get_weather", "Paris")
    ]
    streamed = await gw.generate(
        _req(route, ask, tools=[TOOL], tool_choice="required"), on_token=lambda _: None
    )
    out.served.add(streamed.model_served)
    out.tools_stream = [c.name for c in streamed.tool_calls] == ["get_weather"]
    shaped = await gw.generate(
        _req(route, "Is 91 a prime number? Answer as JSON.", response_format=SCHEMA)
    )
    out.served.add(shaped.model_served)
    try:
        value = json.loads(shaped.content)
        # Schema conformance only. Whether the answer is right is not a capability.
        out.json_schema = (
            isinstance(value, dict)
            and set(value) == {"prime", "reason"}
            and isinstance(value["prime"], bool)
            and isinstance(value["reason"], str)
        )
    except json.JSONDecodeError:
        out.errors.append(f"not JSON: {shaped.content[:80]!r}")
    out.seconds = time.monotonic() - started
    gw.record_capabilities(route, tool_calling=out.tools, json_schema=out.json_schema)
    return out


async def test_lineup_models_through_gateway() -> None:
    lineup = _lineup()
    models = lineup["models"]
    keys = _role_order(lineup)
    declared = {models[k]["route"]: _declared(models[k]) for k in keys}
    gw = LiteLLMGateway.for_openai_compatible(
        os.environ["LLM_BASE_URL"], os.environ.get("LLM_API_KEY"), model_info=declared
    )
    discovered = await gw.discover()
    outcomes = [await _exercise(gw, models[k]["route"]) for k in keys]

    print("\nroute | served | reasoning/completion off | tools | stream tools | json_schema | s")
    for o in outcomes:
        print(
            f"{o.route} | {sorted(o.served)} | {o.reasoning_off}/{o.completion_off} | "
            f"{o.tools} | {o.tools_stream} | {o.json_schema} | {o.seconds:.1f} {o.errors or ''}"
        )
        info = discovered[o.route]
        print(f"   locality={info.locality} family={info.family} ctx={info.context_window}")

    for o in outcomes:
        info = gw.capabilities(o.route)
        assert o.reasoning_off == 0, o
        assert 0 < o.completion_off <= 16, o
        assert not o.errors, o
        assert o.tools and o.tools_stream, o
        assert info.tool_calling == declared[o.route].tool_calling, o
        assert info.json_schema == declared[o.route].json_schema, o
        assert info.locality == "lan", o
