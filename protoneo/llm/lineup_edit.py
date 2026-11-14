"""Editing lineup files from Settings (D-43): any served model on any role.

``assign`` takes a lineup file's data and a model choice per role (a route and
thinking on or off) and returns new data. A role reuses the file's model entry
for that route and thinking state when there is one; otherwise it gets a new
entry, copied from another entry on the same route or built from what the
gateway reports for the route. ``save`` validates the data as a ``Lineup``,
keeps a dated ``.bak`` of the file it replaces, and writes YAML. The active
lineup's name is kept in ``lineups/.active`` so a switch survives a restart.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Callable, Mapping
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from protoneo.core.errors import ValidationFailed
from protoneo.llm.lineup import SUBSCRIPTION_PREFIXES, Lineup
from protoneo.llm.types import ModelCapability, ModelInfo

__all__ = [
    "RoleChoice",
    "assign",
    "phase_plan",
    "read_active",
    "save",
    "write_active",
]

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
THINKING_ON = {"reasoning_effort": "medium"}
CLOUD_NODE = "cloud"
_DEFAULT_CONTEXT = 32768
_PHASE_ROLES = {"synthesize": "synthesizer", "report": "report_writer"}
INTAKE_ROLES = ("vision", "analysis", "fast_structured")
"""Roles that run on a source before any panel turn: figure descriptions, the source's
analysis and structured extraction. They load their models on the node first."""


class RoleChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route: str = Field(min_length=1)
    thinking: bool = False


def _thinks(entry: Mapping[str, Any]) -> bool:
    effort = str((entry.get("thinking") or {}).get("reasoning_effort", "none")).lower()
    return entry.get("thinking") is not None and effort not in ("", "none", "off")


def _key_for(route: str, thinking: bool, taken: Mapping[str, Any]) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", route.split("/", 1)[-1].lower()).strip("_") or "model"
    base = base + ("_think" if thinking else "")
    key, n = base, 2
    while key in taken:
        key, n = f"{base}_{n}", n + 1
    return key


def _new_entry(
    data: dict[str, Any], route: str, thinking: bool, info: ModelInfo | None
) -> dict[str, Any]:
    nodes = data.setdefault("nodes", {})
    if route.startswith(SUBSCRIPTION_PREFIXES):
        node = CLOUD_NODE
        nodes.setdefault(node, {"resident_models": 8})
    else:
        node = route.split("/", 1)[0] if "/" in route else "gateway"
        # An unknown node is assumed to hold one model, the safe default for D-43.
        nodes.setdefault(node, {"resident_models": 1})
    caps = info.capabilities if info is not None else set()
    entry: dict[str, Any] = {
        "route": route, "node": node,
        "family": info.family if info is not None else "other",
        "context_window": (info.max_context if info and info.max_context else _DEFAULT_CONTEXT),
        "capabilities": {
            "tools": ModelCapability.FUNCTION_CALLING in caps,
            "json_schema": ModelCapability.STRUCTURED_OUTPUT in caps,
            "vision": ModelCapability.VISION in caps,
            "reasoning": ModelCapability.EXTENDED_THINKING in caps or thinking,
        },
        "max_tokens": 32000 if node == CLOUD_NODE else 8192,
    }  # fmt: skip
    if thinking:
        entry["thinking"] = dict(THINKING_ON)
    return entry


def _model_key(
    data: dict[str, Any], choice: RoleChoice, info_for: Callable[[str], ModelInfo | None]
) -> str:
    models: dict[str, Any] = data.setdefault("models", {})
    same_route = [(k, m) for k, m in models.items() if m.get("route") == choice.route]
    for key, entry in same_route:
        if _thinks(entry) == choice.thinking:
            return key
    if same_route:
        entry = copy.deepcopy(same_route[0][1])
        if choice.thinking:
            entry["thinking"] = dict(THINKING_ON)
            entry.setdefault("capabilities", {})["reasoning"] = True
        else:
            entry.pop("thinking", None)
    else:
        entry = _new_entry(data, choice.route, choice.thinking, info_for(choice.route))
    key = _key_for(choice.route, choice.thinking, models)
    models[key] = entry
    return key


def assign(
    data: Mapping[str, Any],
    name: str,
    roles: Mapping[str, RoleChoice],
    info_for: Callable[[str], ModelInfo | None],
) -> dict[str, Any]:
    """``data`` named ``name`` with each role in ``roles`` bound to its choice."""
    if not NAME.match(name):
        raise ValidationFailed(f"lineup name {name!r} must be letters, digits, '.', '_' or '-'")
    out = copy.deepcopy(dict(data))
    out["name"] = name
    tree = out.setdefault("roles", {})
    for role, choice in roles.items():
        key = _model_key(out, choice, info_for)
        *parents, leaf = role.split(".")
        node = tree
        for part in parents:
            node = node.setdefault(part, {})
            if not isinstance(node, dict):
                raise ValidationFailed(f"role {role!r} sits under a role that names a model")
        node[leaf] = key
    return out


def validate(data: Mapping[str, Any]) -> Lineup:
    try:
        return Lineup.model_validate(data)
    except ValidationError as exc:
        errors = [f"{'.'.join(map(str, e['loc'])) or 'lineup'}: {e['msg']}" for e in exc.errors()]
        raise ValidationFailed("the lineup is invalid", errors=errors) from exc


def save(home: Path, data: Mapping[str, Any], *, today: date | None = None) -> Lineup:
    """Validate ``data`` and write it as ``lineups/<name>.yaml``, keeping a dated ``.bak``
    of the file it replaces (``<name>.<YYYY-MM-DD>.yaml.bak``, then ``-2``, ``-3``)."""
    lineup = validate(data)
    folder = home / "lineups"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{lineup.name}.yaml"
    if path.is_file():
        stamp = (today or date.today()).isoformat()
        bak, n = folder / f"{lineup.name}.{stamp}.yaml.bak", 2
        while bak.exists():
            bak, n = folder / f"{lineup.name}.{stamp}-{n}.yaml.bak", n + 1
        bak.write_bytes(path.read_bytes())
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(yaml.safe_dump(dict(data), sort_keys=False, allow_unicode=True))
    tmp.replace(path)
    return lineup


def phase_plan(lineup: Lineup) -> list[tuple[str, set[str]]]:
    """The routes each phase calls, for ``Lineup.order_conflicts``: an ``intake`` phase of
    the ``INTAKE_ROLES`` the lineup binds, then each ``phase_order`` phase. ``panel`` is
    every ``panel.*`` role; another phase is the role of its name, or ``synthesizer`` and
    ``report_writer`` for ``synthesize`` and ``report``."""
    roles = lineup.roles()
    intake = {lineup.resolve(r).route for r in INTAKE_ROLES if r in roles}
    plan: list[tuple[str, set[str]]] = [("intake", intake)] if intake else []
    for phase in lineup.phase_order:
        role = _PHASE_ROLES.get(phase, phase)
        picked = [r for r in roles if r == role or r.startswith(f"{role}.")]
        plan.append((phase, {lineup.resolve(r).route for r in picked}))
    return plan


def read_active(home: Path) -> str | None:
    marker = home / "lineups" / ".active"
    try:
        name = marker.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return name if NAME.match(name) and (home / "lineups" / f"{name}.yaml").is_file() else None


def write_active(home: Path, name: str) -> None:
    marker = home / "lineups" / ".active"
    marker.write_text(name + "\n", encoding="utf-8")
