"""One structured extraction call and its interpretation into anchored nodes and edges.

Interpretation is a pure function. Every quote is checked against the span it cites and that
span's neighbors. A node whose quotes all fail stays, flagged unverified. An item with an
unknown span, no evidence or a malformed shape is discarded and counted, as is an edge with
an unknown endpoint, so nothing vanishes silently.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from jsonschema import Draft202012Validator

from apps.review.analysis.contracts import StageDef, edge_item_schema, node_item_schema
from apps.review.analysis.models import AnalysisCitation, AnalysisEdge, AnalysisNode
from protoneo.sdk import (
    ChatMessage,
    ContractViolation,
    JsonSchemaFormat,
    KernelContext,
    LLMRequest,
    LLMResult,
    ModelBinding,
    RenderedPrompt,
    SpanLookup,
    ValidationFailed,
    render_retry,
    served_model_matches,
    verify_quote,
)

__all__ = ["Extraction", "add_usage", "call_stage", "interpret"]

ATTEMPTS = 2
SEED = 0


def add_usage(usage: dict[str, Any], result: LLMResult) -> None:
    for key, value in result.usage.model_dump().items():
        usage[key] = usage.get(key, 0) + value


def _flat(nodes: Any) -> Any:
    """Nodes grouped by type, as the contract asks, become one list with each type named.
    A flat list passes through, so a server that ignores the format still counts."""
    if not isinstance(nodes, dict):
        return nodes
    flat: list[Any] = []
    for kind, group in nodes.items():
        if not isinstance(group, list):
            return None
        flat.extend({**item, "type": kind} if isinstance(item, dict) else item for item in group)
    return flat


def _violations(result: LLMResult) -> tuple[dict[str, Any], list[str]]:
    if result.finish_reason == "length":
        return {}, ["the answer was cut off at the token limit; extract fewer, shorter items"]
    try:
        output = json.loads(result.content)
    except ValueError as exc:
        return {}, [f"the answer is not valid JSON: {exc}"]
    if not isinstance(output, dict):
        return {}, ["the answer must be one JSON object"]
    output = {**output, "nodes": _flat(output.get("nodes"))}
    problems = [
        f"{key!r} must be an array"
        for key in ("nodes", "edges")
        if not isinstance(output.get(key), list)
    ]
    return output, problems


async def call_stage(
    ctx: KernelContext,
    binding: ModelBinding,
    stage: StageDef,
    prompt: RenderedPrompt,
    usage: dict[str, Any],
) -> dict[str, Any]:
    """The stage's validated output. One retry shows the violations and never the rejected
    answer. Raises ``ContractViolation`` when the retry fails too (rule 13)."""
    contract = stage.contract()
    fmt = None
    if ctx.llm.capabilities(binding.route).json_schema:
        fmt = JsonSchemaFormat(name=stage.kind, json_schema=contract.schema_)
    inference = binding.inference.model_copy(update={"temperature": 0})
    problems: list[str] = []
    for attempt in range(1, ATTEMPTS + 1):
        user = render_retry(prompt.user, problems, contract) if problems else prompt.user
        req = LLMRequest(
            model=binding.route, response_format=fmt, inference=inference, seed=SEED,
            messages=[ChatMessage(role="system", content=prompt.system),
                      ChatMessage(role="user", content=user)],
            tags={"app": "review", "kind": stage.kind, "attempt": str(attempt)},
        )  # fmt: skip
        result = await ctx.llm.generate(req)
        add_usage(usage, result)
        if not served_model_matches(req.model, result.model_served):
            raise ValidationFailed(
                f"served model {result.model_served!r} instead of the requested {req.model!r}"
            )
        output, problems = _violations(result)
        if not problems:
            return output
    raise ContractViolation(problems)


@dataclass(frozen=True)
class Extraction:
    nodes: list[AnalysisNode]
    edges: list[AnalysisEdge]
    dropped: int


def _key(node_type: str, label: str) -> tuple[str, str]:
    return node_type, " ".join(label.casefold().split())


def _valid(schema: dict[str, Any], item: Any) -> bool:
    return bool(Draft202012Validator(schema).is_valid(item))


class _Builder:
    """Accumulates one stage's items on top of the nodes earlier stages produced."""

    def __init__(self, stage: StageDef, lookup: SpanLookup, known: list[AnalysisNode]) -> None:
        self.stage = stage
        self.lookup = lookup
        self.nodes = {n.node_id: n for n in known}
        self.by_label = {_key(n.type, n.label): n.node_id for n in known}
        self.local: dict[str, str] = {}
        self.dropped = 0

    def add_node(self, raw: Any) -> None:
        if not _valid(node_item_schema(self.stage), raw) or not raw["label"].strip():
            self.dropped += 1
            return
        citations, unknown = self._citations(raw.get("evidence", []))
        local_id = raw["id"]
        key = _key(raw["type"], raw["label"])
        node_id = self.by_label.get(key) or f"n{len(self.nodes) + 1}"
        if not citations or self.local.get(local_id, node_id) != node_id:
            self.dropped += 1  # no anchor, or an id the answer already used for another node
            return
        self.dropped += unknown
        self.local[local_id] = node_id
        self.by_label[key] = node_id
        self.nodes[node_id] = self._merged(node_id, raw, citations)

    def _citations(self, evidence: list[dict[str, str]]) -> tuple[list[AnalysisCitation], int]:
        citations: list[AnalysisCitation] = []
        unknown = 0
        for entry in evidence:
            span = self.lookup.resolve(entry["span"])
            if span is None:
                unknown += 1
                continue
            status = verify_quote(entry["quote"], span, self.lookup.neighbors(span))
            citations.append(
                AnalysisCitation(span_id=span.span_id, quote=entry["quote"], verification=status)
            )
        return citations, unknown

    def _merged(
        self, node_id: str, raw: dict[str, Any], citations: list[AnalysisCitation]
    ) -> AnalysisNode:
        old = self.nodes.get(node_id)
        combined = list(dict.fromkeys([*(old.citations if old else []), *citations]))
        anchor = next((c for c in combined if c.verification == "verified"), combined[0])
        span = self.lookup.resolve(anchor.span_id)
        path = span.locator.section_path if span else []
        return AnalysisNode(
            node_id=node_id, type=raw["type"], label=old.label if old else raw["label"].strip(),
            detail=(old.detail if old else "") or str(raw.get("detail", "")).strip(),
            citations=combined, verified=any(c.verification == "verified" for c in combined),
            page=span.locator.page if span else None, section=path[-1] if path else None,
        )  # fmt: skip

    def edges(self, raws: list[Any]) -> list[AnalysisEdge]:
        out: dict[tuple[str, str, str], AnalysisEdge] = {}
        for raw in raws:
            edge = self._edge(raw)
            if edge is None:
                self.dropped += 1
            else:
                out[(edge.source, edge.target, edge.type)] = edge
        return list(out.values())

    def _edge(self, raw: Any) -> AnalysisEdge | None:
        if not _valid(edge_item_schema(self.stage), raw):
            return None
        source, target = self._endpoint(raw["source"]), self._endpoint(raw["target"])
        if source is None or target is None or source == target:
            return None
        return AnalysisEdge(source=source, target=target, type=raw["type"])

    def _endpoint(self, ref: str) -> str | None:
        return self.local.get(ref) or (ref if ref in self.nodes else None)


def interpret(
    stage: StageDef, output: dict[str, Any], lookup: SpanLookup, known: list[AnalysisNode]
) -> Extraction:
    """``known`` plus this stage's nodes, this stage's edges, and what it discarded."""
    builder = _Builder(stage, lookup, known)
    for raw in output["nodes"]:
        builder.add_node(raw)
    edges = builder.edges(output["edges"])
    return Extraction(list(builder.nodes.values()), edges, builder.dropped)
