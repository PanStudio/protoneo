"""The two extraction stages: their vocabulary, output contracts and prompts.

A contract violation is an answer that is not a JSON object holding the ``nodes`` and
``edges`` arrays; it costs a retry. A single bad item inside a good answer does not. It is
dropped and counted, because repeating a whole-paper call on the shared GPU to repair one
node buys little.

The answer's size is bounded in the schema it is decoded under: a dense paper otherwise
yields more items than the token limit holds, and a cut-off answer is lost whole. Nodes
come grouped by type with a quota each, because one shared cap is spent on the first type
the model lists and leaves nothing for the rest or for the edges. The bounds apply only to
the requested format; an item that arrives longer is still kept.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, get_args

from apps.review.analysis.models import EdgeType, StageId
from apps.review.policy import load_prompt
from protoneo.sdk import OutputContract, RenderedPrompt, Span, render_source

__all__ = [
    "ORDER",
    "STAGES",
    "StageDef",
    "contract_version",
    "edge_item_schema",
    "node_item_schema",
    "render_stage",
]

_SYSTEM_PROMPT = "analysis_system.md"
_ALL_EDGES = tuple(get_args(EdgeType))


@dataclass(frozen=True)
class StageDef:
    id: StageId
    label: str
    kind: str
    """The request's ``kind`` tag and the ``response_format`` name."""
    prompt: str
    quota: tuple[tuple[str, int], ...]
    """Each node type with the most nodes of it one answer holds, in answer order."""
    edge_types: tuple[str, ...]
    max_edges: int

    @property
    def node_types(self) -> tuple[str, ...]:
        return tuple(t for t, _ in self.quota)

    def contract(self) -> OutputContract:
        schema = _schema(self)
        listed = json.dumps(schema, ensure_ascii=False)
        limits = ", ".join(f"{n} {t}" for t, n in self.quota)
        return OutputContract(
            schema=schema,
            instructions=(
                f"Group the nodes by type. Return at most {limits} nodes, and at most "
                f"{self.max_edges} edges. When the document states more, keep those most "
                "central to its contributions and its evaluation. Return one JSON object "
                f"matching this JSON Schema:\n{listed}"
            ),
        )


STAGES: dict[StageId, StageDef] = {
    "claims": StageDef(
        id="claims", label="Claims map", kind="analysis_claims", prompt="analysis_claims.md",
        quota=(("contribution", 6), ("claim", 14), ("limitation", 6), ("assumption", 4)),
        edge_types=("supports", "limits", "assumes"), max_edges=40,
    ),
    "graph": StageDef(
        id="graph", label="Graph", kind="analysis_graph", prompt="analysis_graph.md",
        quota=(("method", 8), ("workload", 6), ("metric", 6), ("baseline", 5), ("result", 12)),
        edge_types=_ALL_EDGES, max_edges=50,
    ),
}  # fmt: skip
ORDER: tuple[StageId, ...] = ("claims", "graph")


def contract_version() -> str:
    """A digest of every prompt and contract the analysis is built from. A finished analysis
    built under another digest is rebuilt."""
    parts = [load_prompt(_SYSTEM_PROMPT)]
    for stage_id in ORDER:
        stage = STAGES[stage_id]
        parts += [load_prompt(stage.prompt), json.dumps(_schema(stage), sort_keys=True)]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:12]


def _text(limit: int | None) -> dict[str, Any]:
    return {"type": "string"} if limit is None else {"type": "string", "maxLength": limit}


def _evidence(bounded: bool) -> dict[str, Any]:
    span, quote = (16, 300) if bounded else (None, None)
    return {
        "type": "object", "additionalProperties": False, "required": ["span", "quote"],
        "properties": {"span": _text(span), "quote": _text(quote)},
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
            "evidence": {"type": "array", "items": _evidence(False)},
        },
    }  # fmt: skip


def _typed_node() -> dict[str, Any]:
    """A node inside its type's group, with the bounds it is decoded under."""
    return {
        "type": "object", "additionalProperties": False,
        "required": ["id", "label", "detail", "evidence"],
        "properties": {
            "id": _text(24), "label": _text(200), "detail": _text(300),
            "evidence": {"type": "array", "items": _evidence(True), "maxItems": 2},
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
            "nodes": {
                "type": "object", "additionalProperties": False,
                "required": list(stage.node_types),
                "properties": {
                    t: {"type": "array", "items": _typed_node(), "maxItems": n}
                    for t, n in stage.quota
                },
            },
            "edges": {"type": "array", "items": _edge(stage.edge_types),
                      "maxItems": stage.max_edges},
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
