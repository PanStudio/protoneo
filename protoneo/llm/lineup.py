"""Lineup profiles (D-24): one file maps roles to gateway routes for a hardware setup.

A lineup lives at ``$PROTONEO_HOME/lineups/<name>.yaml`` outside the repo,
because it names private infrastructure. It declares the gateway env vars,
the thinking-off request fields (D-23), node residency, per-model routes and
capabilities, and a role tree whose nested mappings flatten to dotted names
such as ``panel.technical``.

``resolve(role)`` returns a ``ModelBinding`` whose ``inference`` feeds
``gateway_litellm.thinking_controls`` directly. ``model_infos()`` gives the
gateway the declared capabilities so they override discovery.
Roles may bind ``codex/<model>`` routes, which the ChatGPT subscription
adapter serves: they count as ``cloud`` and are not expected in discovery.
``order_conflicts`` is the pure check the runtime calls at run creation so a
single-resident node never reloads a model it already swapped out.
"""

from __future__ import annotations

import os
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from protoneo.core.errors import NotFound, ValidationFailed
from protoneo.core.spec import InferenceParams
from protoneo.llm.node_gate import NodeSlot
from protoneo.llm.types import ModelCapability, ModelInfo, ModelTier
from protoneo.store.paths import protoneo_home

__all__ = ["Lineup", "LineupModel", "LineupNode", "ModelBinding"]

DEFAULT_MAX_TOKENS = 8192
SUBSCRIPTION_PREFIXES = ("codex/", "claude/")
REMOVED_PREFIXES = {"copilot/": "GitHub Copilot routes were removed (D-42)"}
_OFF_EFFORTS = frozenset({"", "none", "off"})
_CAPABILITY_FLAGS: dict[str, ModelCapability] = {
    "tools": ModelCapability.FUNCTION_CALLING,
    "json_schema": ModelCapability.STRUCTURED_OUTPUT,
    "vision": ModelCapability.VISION,
    "reasoning": ModelCapability.EXTENDED_THINKING,
}


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class GatewayEnv(_Strict):
    """Names of the env vars that hold the gateway URL and key. Never the values."""

    base_url_env: str = "LLM_BASE_URL"
    api_key_env: str = "LLM_API_KEY"


class LineupNode(BaseModel):
    """A host that serves models. Descriptive keys beyond these are kept as extras."""

    model_config = ConfigDict(frozen=True, extra="allow")

    resident_models: int = Field(ge=1)
    swap_s: float | None = None


class DeclaredCapabilities(_Strict):
    tools: bool = False
    json_schema: bool = False
    vision: bool = False
    reasoning: bool = False

    def as_set(self) -> frozenset[ModelCapability]:
        flags = self.model_dump()
        caps = {cap for flag, cap in _CAPABILITY_FLAGS.items() if flags[flag]}
        return frozenset(caps | {ModelCapability.STREAMING})


class LineupModel(_Strict):
    route: str = Field(min_length=1)
    node: str
    family: str
    context_window: int = Field(ge=1)
    capabilities: DeclaredCapabilities = Field(default_factory=DeclaredCapabilities)
    measured: dict[str, Any] = {}
    thinking: dict[str, Any] | None = None
    max_tokens: int | None = Field(default=None, ge=1)
    server_args: Any = None

    @field_validator("route")
    @classmethod
    def _supported_kind(cls, route: str) -> str:
        for prefix, why in REMOVED_PREFIXES.items():
            if route.startswith(prefix):
                raise ValueError(
                    f"route {route!r}: the {prefix} route kind is no longer supported; {why}. "
                    "Use a codex/, claude/ or gateway route."
                )
        return route


class ModelBinding(_Strict):
    """What a role runs on: the route plus the request settings for it."""

    role: str
    model_key: str
    route: str
    node: str
    family: str
    context_window: int
    capabilities: frozenset[ModelCapability]
    inference: InferenceParams
    thinking: bool


def _subscription(route: str) -> bool:
    """Routes a subscription adapter serves, not the LiteLLM gateway."""
    return route.startswith(SUBSCRIPTION_PREFIXES)


def _deep_merge(base: Mapping[str, Any], top: Mapping[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in top.items():
        below = merged.get(key)
        if isinstance(below, Mapping) and isinstance(value, Mapping):
            merged[key] = _deep_merge(below, value)
        else:
            merged[key] = value
    return merged


def _flatten_roles(tree: Mapping[str, Any], prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in tree.items():
        name = f"{prefix}{key}"
        if isinstance(value, str):
            flat[name] = value
        elif isinstance(value, Mapping) and value:
            flat.update(_flatten_roles(value, f"{name}."))
        else:
            raise ValueError(f"role {name!r} must name a model key or hold nested roles")
    return flat


class Lineup(BaseModel):
    """A validated lineup file. Load it with ``Lineup.load``."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    name: str = Field(min_length=1)
    gateway: GatewayEnv = Field(default_factory=GatewayEnv)
    thinking_off: dict[str, Any] = {}
    nodes: dict[str, LineupNode]
    models: dict[str, LineupModel]
    role_tree: dict[str, Any] = Field(alias="roles")
    phase_order: list[str] = []
    known_tradeoffs: Any = None

    @model_validator(mode="after")
    def _consistent(self) -> Lineup:
        problems = [
            f"model {key!r} names unknown node {model.node!r}"
            for key, model in self.models.items()
            if model.node not in self.nodes
        ]
        problems += self._role_problems(_flatten_roles(self.role_tree))
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def _role_problems(self, roles: Mapping[str, str]) -> list[str]:
        return [
            f"role {role!r} names unknown model {key!r}"
            for role, key in roles.items()
            if key not in self.models
        ]

    # Loading

    @classmethod
    def load(cls, name: str | None = None, *, home: Path | None = None) -> Lineup:
        """Read ``<home>/lineups/<name>.yaml``. Name and home default to the env."""
        chosen = name or os.environ.get("PROTONEO_LINEUP")
        if not chosen:
            raise ValidationFailed("no lineup named: pass a name or set PROTONEO_LINEUP")
        root = home or protoneo_home()
        path = root / "lineups" / f"{chosen}.yaml"
        if not path.is_file():
            raise NotFound(f"no lineup file at {path}")
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValidationFailed(f"lineup {path} is not a mapping")
        try:
            return cls.model_validate(data)
        except ValidationError as exc:
            errors = [
                f"{'.'.join(map(str, e['loc'])) or 'lineup'}: {e['msg']}" for e in exc.errors()
            ]
            raise ValidationFailed(f"lineup {path} is invalid", errors=errors) from exc

    def endpoint(self, environ: Mapping[str, str] | None = None) -> tuple[str, str | None]:
        """The gateway base URL and API key, read from the env vars the lineup names."""
        env = os.environ if environ is None else environ
        base_url = env.get(self.gateway.base_url_env)
        if not base_url:
            raise ValidationFailed(
                f"lineup {self.name!r} needs {self.gateway.base_url_env} set"
            )
        return base_url, env.get(self.gateway.api_key_env) or None

    # Roles

    def roles(self) -> dict[str, str]:
        """Dotted role name to model key, in file order."""
        return _flatten_roles(self.role_tree)

    def resolve(self, role: str) -> ModelBinding:
        roles = self.roles()
        if role not in roles:
            raise NotFound(f"lineup {self.name!r} has no role {role!r}; known: {sorted(roles)}")
        key = roles[role]
        model = self.models[key]
        thinking, inference = self._inference(model)
        return ModelBinding(
            role=role,
            model_key=key,
            route=model.route,
            node=model.node,
            family=model.family,
            context_window=model.context_window,
            capabilities=model.capabilities.as_set(),
            inference=inference,
            thinking=thinking,
        )

    def binding_for_route(self, route_or_key: str) -> tuple[str, InferenceParams] | None:
        """The route and request settings for a lineup model key or route, or ``None``.
        A route several models share takes the first such model in file order."""
        model = self.models.get(route_or_key) or next(
            (m for m in self.models.values() if m.route == route_or_key), None
        )
        if model is None:
            return None
        return model.route, self._inference(model)[1]

    def panel_roles(self, prefix: str = "panel") -> dict[str, ModelBinding]:
        """Bindings for ``<prefix>.<suffix>`` roles keyed by suffix, in file order."""
        lead = f"{prefix}."
        return {
            role[len(lead):]: self.resolve(role)
            for role in self.roles()
            if role.startswith(lead)
        }

    def _inference(self, model: LineupModel) -> tuple[bool, InferenceParams]:
        """Thinking-off fields merged with the model's own ``thinking`` entry (D-23).

        ``reasoning_effort`` becomes the typed field and everything else goes to
        ``extra_body``, so ``thinking_controls`` emits each control exactly once.
        """
        fields = _deep_merge(self.thinking_off, model.thinking or {})
        effort = str(fields.pop("reasoning_effort", "none") or "none").strip().lower()
        thinking = model.thinking is not None and effort not in _OFF_EFFORTS
        template = dict(fields.get("chat_template_kwargs") or {})
        template["enable_thinking"] = thinking
        fields["chat_template_kwargs"] = template
        return thinking, InferenceParams(
            reasoning_effort=effort if thinking else "none",
            max_tokens=model.max_tokens or DEFAULT_MAX_TOKENS,
            extra_body=fields,
        )

    # Gateway

    def model_infos(self) -> dict[str, ModelInfo]:
        """Declared ``ModelInfo`` per route, for ``LiteLLMGateway(model_info=...)``.

        Lineup nodes are LAN hosts by declaration, so locality is
        ``lan`` and it overrides what discovery infers from the api_base.
        Subscription routes are ``cloud``.
        """
        return {
            model.route: ModelInfo(
                model_id=model.route,
                provider=model.node,
                family=model.family,
                max_context=model.context_window,
                capabilities=set(model.capabilities.as_set()),
                locality="cloud" if _subscription(model.route) else "lan",
                tier=ModelTier.SUBSCRIPTION if _subscription(model.route) else ModelTier.LOCAL,
                runtime_location="cloud" if _subscription(model.route) else "lan",
                display_name=key,
            )
            for key, model in self.models.items()
        }

    def validate_against(self, available_routes: Collection[str]) -> list[str]:
        """Problems that stop this lineup from running on a gateway listing these routes."""
        available = set(available_routes)
        problems = self._role_problems(self.roles())
        problems += [
            f"model {key!r} route {model.route!r} is not served by the gateway"
            for key, model in self.models.items()
            if model.route not in available and not _subscription(model.route)
        ]
        return problems

    # Phase ordering

    def node_residency(self, node: str) -> int:
        if node not in self.nodes:
            raise NotFound(f"lineup {self.name!r} has no node {node!r}")
        return self.nodes[node].resident_models

    def node_slots(self) -> dict[str, NodeSlot]:
        """Per gateway route, its node and that node's resident model count (D-43).
        Subscription routes are left out: their providers schedule them."""
        return {
            m.route: NodeSlot(m.node, self.node_residency(m.node))
            for m in self.models.values()
            if not _subscription(m.route)
        }

    def _node_of(self) -> dict[str, str]:
        return {model.route: model.node for model in self.models.values()}

    def model_loads(self, phases: Sequence[tuple[str, Collection[str]]]) -> dict[str, list[str]]:
        """Per node, the routes loaded in order when ``phases`` run in sequence.

        Residency is simulated as least-recently-used with the node's
        ``resident_models`` slots. Routes outside the lineup are ignored.
        """
        node_of = self._node_of()
        resident: dict[str, list[str]] = {node: [] for node in self.nodes}
        loads: dict[str, list[str]] = {node: [] for node in self.nodes}
        for _, routes in phases:
            for route in sorted(r for r in set(routes) if r in node_of):
                slots = resident[node_of[route]]
                if route in slots:
                    slots.remove(route)
                else:
                    loads[node_of[route]].append(route)
                    if len(slots) >= self.node_residency(node_of[route]):
                        slots.pop(0)
                slots.append(route)
        return loads

    def order_conflicts(self, phases: Sequence[tuple[str, Collection[str]]]) -> list[str]:
        """Warnings for phase orders that make a node swap more than it must.

        A phase that needs more models on one node than the node holds swaps
        within the phase. A model loaded again after being swapped out means
        the order interleaves models, for example A then B then A on one slot.
        """
        node_of = self._node_of()
        warnings: list[str] = []
        for phase, routes in phases:
            by_node: dict[str, set[str]] = {}
            for route in routes:
                if route in node_of:
                    by_node.setdefault(node_of[route], set()).add(route)
            for node, used in sorted(by_node.items()):
                if len(used) > self.node_residency(node):
                    warnings.append(
                        f"phase {phase!r} uses {len(used)} models on node {node!r}, "
                        f"which holds {self.node_residency(node)}: {sorted(used)}"
                    )
        for node, loaded in self.model_loads(phases).items():
            again = sorted({r for r in loaded if loaded.count(r) > 1})
            if again:
                warnings.append(
                    f"node {node!r} loads {again} more than once; run every phase on "
                    f"one model before the phases on the next (load order {loaded})"
                )
        return warnings
