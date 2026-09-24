"""The active lineup against the live gateway (D-24).

Every route the lineup names must be served by the gateway, and the
declared capabilities must reach ``LiteLLMGateway``. Then one call on the
panel binding and one on the synthesizer binding check that each returns
content from the requested route. On a single-resident node that shares both
models this pays exactly one swap, which is the cheap proxy for the phase
ordering check the integration run verifies.
"""

from __future__ import annotations

import time

import pytest

from protoneo.core.errors import NotFound
from protoneo.llm.gateway_litellm import LiteLLMGateway
from protoneo.llm.lineup import Lineup, ModelBinding
from protoneo.llm.types import ChatMessage, LLMRequest


def _lineup() -> Lineup:
    try:
        return Lineup.load()
    except NotFound as exc:
        pytest.skip(str(exc))


async def _call(gw: LiteLLMGateway, binding: ModelBinding) -> tuple[str, str, float]:
    started = time.monotonic()
    inference = binding.inference.model_copy(
        update={"max_tokens": min(binding.inference.max_tokens, 2048)}
    )
    result = await gw.generate(
        LLMRequest(
            model=binding.route,
            messages=[ChatMessage(role="user", content="Reply with the single word: ready.")],
            inference=inference,
        )
    )
    return result.model_served, result.content.strip(), time.monotonic() - started


async def test_lineup_routes_and_bindings_on_gateway() -> None:
    lineup = _lineup()
    base_url, api_key = lineup.endpoint()
    gw = LiteLLMGateway.for_openai_compatible(base_url, api_key, model_info=lineup.model_infos())
    discovered = await gw.discover()
    problems = lineup.validate_against(discovered)
    print(f"\nlineup {lineup.name}: {len(lineup.models)} routes, problems={problems}")
    assert problems == []
    for key, model in lineup.models.items():
        info = gw.capabilities(model.route)
        print(f"  {key}: {model.route} family={info.family} ctx={info.context_window} "
              f"locality={info.locality} tools={info.tool_calling} json={info.json_schema}")
        assert info.context_window == model.context_window
        assert info.family == model.family

    panel = next(iter(lineup.panel_roles().values()))
    synth = lineup.resolve("synthesizer")
    phases = [("panel", {b.route for b in lineup.panel_roles().values()}), ("synth", {synth.route})]
    assert lineup.order_conflicts(phases) == []
    for binding in (panel, synth):
        served, content, seconds = await _call(gw, binding)
        print(f"  {binding.role} -> {binding.route}: served={served} thinking={binding.thinking} "
              f"{seconds:.1f}s content={content[:40]!r}")
        assert served == binding.route
        assert content
