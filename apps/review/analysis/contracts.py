"""The two extraction stages: their vocabulary, output contracts and prompts.

A contract violation is an answer that is not a JSON object holding the ``nodes`` and
``edges`` arrays; it costs a retry. A single bad item inside a good answer does not. It is
dropped and counted, because repeating a whole-paper call on the shared GPU to repair one
node buys little.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, get_args

from apps.review.analysis.models import EdgeType, StageId
from apps.review.policy import load_prompt
from protoneo.sdk import OutputContract, RenderedPrompt, Span, render_source

__all__ = ["ORDER", "STAGES", "StageDef", "edge_item_schema", "node_item_schema", "render_stage"]

_SYSTEM_PROMPT = "analysis_system.md"
_ALL_EDGES = tuple(get_args(EdgeType))


@dataclass(frozen=True)
class StageDef:
    id: StageId
    label: str
    kind: str
    """The request's ``kind`` tag and the ``response_format`` name."""
    prompt: str
    node_types: tuple[str, ...]
    edge_types: tuple[str, ...]

    def contract(self) -> OutputContract:
        schema = _schema(self)
        listed = json.dumps(schema, sort_keys=True, ensure_ascii=False)
        return OutputContract(
            schema=schema,
            instructions=f"Return one JSON object matching this JSON Schema:\n{listed}",
        )


STAGES: dict[StageId, StageDef] = {
    "claims": StageDef(
        id="claims", label="Claims map", kind="analysis_claims", prompt="analysis_claims.md",
        node_types=("contribution", "claim", "limitation", "assumption"),
        edge_types=("supports", "limits", "assumes"),
    ),
    "graph": StageDef(
        id="graph", label="Graph", kind="analysis_graph", prompt="analysis_graph.md",
        node_types=("method", "workload", "metric", "baseline", "result"),
        edge_types=_ALL_EDGES,
    ),
}  # fmt: skip
ORDER: tuple[StageId, ...] = ("claims", "graph")

_EVIDENCE = {
    "type": "object", "additionalProperties": False, "required": ["span", "quote"],
    "properties": {"span": {"type": "string"}, "quote": {"type": "string"}},
}  # fmt: skip


def _node(types: tuple[str, ...]) -> dict[str, Any]:
    return {
        "type": "object", "additionalProperties": False,
        "required": ["id", "type", "label", "detail", "evidence"],
        "properties": {
            "id": {"type": "string"},
            "type": {"type": "string", "enum": list(types)},
            "label": {"type": "string"},
            "detail": {"type": "string"},
            "evidence": {"type": "array", "items": _EVIDENCE},
        },
    }  # fmt: skip


def _edge(types: tuple[str, ...]) -> dict[str, Any]:
    return {
        "type": "object", "additionalProperties": False,
        "required": ["source", "target", "type"],
        "properties": {
            "source": {"type": "string"},
            "target": {"type": "string"},
            "type": {"type": "string", "enum": list(types)},
        },
    }  # fmt: skip


def _schema(stage: StageDef) -> dict[str, Any]:
    return {
        "type": "object", "additionalProperties": False, "required": ["nodes", "edges"],
        "properties": {
            "nodes": {"type": "array", "items": _node(stage.node_types)},
            "edges": {"type": "array", "items": _edge(stage.edge_types)},
        },
    }  # fmt: skip


def node_item_schema(stage: StageDef) -> dict[str, Any]:
    """A node as checked on arrival. ``detail`` and ``evidence`` may be absent: a missing
    detail is empty, and a node without evidence is counted as such when it is dropped."""
    return {**_node(stage.node_types), "required": ["id", "type", "label"]}


def edge_item_schema(stage: StageDef) -> dict[str, Any]:
    return _edge(stage.edge_types)


def render_stage(stage: StageDef, spans: list[Span], known: list[str]) -> RenderedPrompt:
    """The source leads and the system message is shared, so a prefix cache on the model's
    server reuses the source between the two stages. ``known`` lists earlier nodes."""
    sections = [
        f"=== SOURCE ===\n{render_source(spans)}",
        f"=== TASK ===\n{load_prompt(stage.prompt)}",
    ]
    if known:
        sections.append("=== NODES ALREADY EXTRACTED ===\n" + "\n".join(known))
    sections.append(f"=== OUTPUT ===\n{stage.contract().instructions}")
    return RenderedPrompt(system=load_prompt(_SYSTEM_PROMPT), user="\n\n".join(sections))
