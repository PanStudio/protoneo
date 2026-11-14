"""Lineup profiles (D-24) on a synthetic lineup in a tmp dir: no network."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from protoneo.core.errors import NotFound, ValidationFailed
from protoneo.llm.gateway_litellm import LiteLLMGateway, thinking_controls
from protoneo.llm.lineup import Lineup
from protoneo.llm.types import ModelCapability

FAST = "alpha/fast-model"
DEEP = "alpha/deep-model@q5"
SIDE = "beta/side-model"


def _data() -> dict[str, Any]:
    return {
        "name": "fake",
        "gateway": {"base_url_env": "FAKE_URL", "api_key_env": "FAKE_KEY"},
        "thinking_off": {
            "reasoning_effort": "none",
            "chat_template_kwargs": {"enable_thinking": False},
        },
        "nodes": {
            "alpha": {"resident_models": 1, "swap_s": 11, "runtime": "any"},
            "beta": {"resident_models": 2},
        },
        "models": {
            "fast": {
                "route": FAST, "node": "alpha", "family": "fam_a", "context_window": 100000,
                "capabilities": {"tools": True, "json_schema": True, "vision": False},
                "measured": {"decode_tps": 300, "anything": [1, 2]},
            },
            "deep": {
                "route": DEEP, "node": "alpha", "family": "fam_b", "context_window": 131328,
                "capabilities": {"tools": True, "json_schema": True, "vision": True,
                                 "reasoning": True},
                "thinking": {"reasoning_effort": "medium"},
                "max_tokens": 16384,
            },
            "side": {
                "route": SIDE, "node": "beta", "family": "fam_c", "context_window": 50000,
                "capabilities": {"tools": True, "json_schema": False, "vision": False},
                "server_args": "--parallel 1",
            },
        },
        "roles": {
            "dev": "fast",
            "panel": {"first": "fast", "second": "side", "third": "fast"},
            "synthesizer": "deep",
        },
        "phase_order": ["panel", "synthesize"],
        "known_tradeoffs": ["free text"],
    }


def _write(tmp_path: Path, data: dict[str, Any], name: str = "fake") -> Path:
    (tmp_path / "lineups").mkdir(exist_ok=True)
    (tmp_path / "lineups" / f"{name}.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    return tmp_path


@pytest.fixture
def lineup(tmp_path: Path) -> Lineup:
    return Lineup.load("fake", home=_write(tmp_path, _data()))


def test_loads_from_env_and_flattens_roles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(_write(tmp_path, _data())))
    monkeypatch.setenv("PROTONEO_LINEUP", "fake")
    loaded = Lineup.load()
    assert loaded.roles() == {
        "dev": "fast", "panel.first": "fast", "panel.second": "side",
        "panel.third": "fast", "synthesizer": "deep",
    }
    assert list(loaded.panel_roles()) == ["first", "second", "third"]
    assert loaded.panel_roles()["second"].route == SIDE
    assert loaded.endpoint({"FAKE_URL": "http://gw/v1"}) == ("http://gw/v1", None)
    with pytest.raises(NotFound):
        loaded.resolve("panel")


@pytest.mark.parametrize(
    ("path", "value", "needle"),
    [
        (("roles", "judge"), "missing", "unknown model 'missing'"),
        (("models", "side", "node"), "gamma", "unknown node 'gamma'"),
        (("surprise",), 1, "surprise"),
        (("models", "fast", "capabilities", "telepathy"), True, "telepathy"),
        (("models", "side", "route"), "copilot/gpt-6-luna", "copilot/ route kind is no longer"),
    ],
)
def test_load_rejects_inconsistent_lineups(
    tmp_path: Path, path: tuple[str, ...], value: Any, needle: str
) -> None:
    data = _data()
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValidationFailed) as caught:
        Lineup.load("fake", home=_write(tmp_path, data))
    assert needle in str(caught.value.errors)


def test_validate_against_rejects_unknown_routes(lineup: Lineup) -> None:
    assert lineup.validate_against([FAST, DEEP, SIDE, "other/model"]) == []
    problems = lineup.validate_against([FAST, SIDE])
    assert problems == ["model 'deep' route 'alpha/deep-model@q5' is not served by the gateway"]


def test_thinking_off_binding_sends_each_control_once(lineup: Lineup) -> None:
    binding = lineup.resolve("panel.second")
    assert (binding.model_key, binding.node, binding.family) == ("side", "beta", "fam_c")
    assert binding.thinking is False
    assert binding.inference.max_tokens == 8192
    assert binding.inference.reasoning_effort == "none"
    assert thinking_controls(binding.inference) == {
        "reasoning_effort": "none",
        "chat_template_kwargs": {"enable_thinking": False},
    }


def test_thinking_on_binding_merges_model_entry(lineup: Lineup) -> None:
    binding = lineup.resolve("synthesizer")
    assert binding.thinking is True
    assert binding.context_window == 131328
    assert binding.inference.max_tokens == 16384
    assert binding.inference.reasoning_effort == "medium"
    assert ModelCapability.EXTENDED_THINKING in binding.capabilities
    assert thinking_controls(binding.inference) == {
        "reasoning_effort": "medium",
        "chat_template_kwargs": {"enable_thinking": True},
    }


def test_model_infos_override_gateway_defaults(lineup: Lineup) -> None:
    gw = LiteLLMGateway.for_openai_compatible("http://gw/v1", None, model_info=lineup.model_infos())
    deep, side = gw.capabilities(DEEP), gw.capabilities(SIDE)
    assert (deep.family, deep.context_window, deep.locality) == ("fam_b", 131328, "lan")
    assert deep.vision and deep.reasoning and deep.tool_calling
    assert side.tool_calling and not side.json_schema


def test_order_conflicts_flags_interleaving_on_single_resident_node(lineup: Lineup) -> None:
    assert lineup.node_residency("alpha") == 1
    clean = [("independent", {FAST, SIDE}), ("debate", {FAST, SIDE}), ("synthesize", {DEEP})]
    assert lineup.order_conflicts(clean) == []
    assert lineup.model_loads(clean)["alpha"] == [FAST, DEEP]
    interleaved = [("independent", {FAST}), ("synthesize", {DEEP}), ("debate", {FAST})]
    [warning] = lineup.order_conflicts(interleaved)
    assert "'alpha'" in warning and FAST in warning
    mixed = lineup.order_conflicts([("all", {FAST, DEEP, SIDE})])
    assert any("phase 'all' uses 2 models on node 'alpha'" in w for w in mixed)


def test_switching_the_active_lineup_adds_and_never_drops_routes(tmp_path: Path) -> None:
    from protoneo.llm.active import ActiveLineup
    from protoneo.llm.node_gate import NodeGate

    first = Lineup.load("fake", home=_write(tmp_path, _data()))
    data = _data()
    data["name"] = "other"
    data["models"]["side"]["route"] = "beta/new-model"
    second = Lineup.load("other", home=_write(tmp_path, data, "other"))
    gateway = LiteLLMGateway("http://gw/v1", model_info=first.model_infos())
    gate = NodeGate(gateway, first.node_slots())
    active = ActiveLineup(first, gateways=[gateway], node_gate=gate)
    active.use(second)
    assert active.current is second
    # A run still calling the first lineup's side route keeps its declared window.
    assert gateway.capabilities(SIDE).max_context == 50000
    assert gateway.capabilities("beta/new-model").max_context == 50000
    assert gate.loads("beta") == [] and set(gate._slots) >= {SIDE, "beta/new-model"}


def test_swap_warnings_count_intake_before_the_panel(tmp_path: Path) -> None:
    from protoneo.llm.lineup_edit import phase_plan

    data = _data()
    data["roles"] = {"vision": "deep", "analysis": "fast", "panel": {"first": "fast"},
                     "synthesizer": "deep"}  # fmt: skip
    lineup = Lineup.load("fake", home=_write(tmp_path, data))
    plan = phase_plan(lineup)
    assert plan == [("intake", {DEEP, FAST}), ("panel", {FAST}), ("synthesize", {DEEP})]
    warnings = lineup.order_conflicts(plan)
    assert any("phase 'intake' uses 2 models on node 'alpha'" in w for w in warnings)
    # Intake leaves fast loaded for the panel, so the synthesizer loads deep a second time.
    assert lineup.model_loads(plan)["alpha"] == [DEEP, FAST, DEEP]
    assert any("loads ['alpha/deep-model@q5'] more than once" in w for w in warnings)
