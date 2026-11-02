"""``review.graph.query``: deterministic questions over a source's finished analysis.

No model calls. Panelists reach the analysis only through this tool (D-33). Answers carry
verified nodes and their verified quotes, each with the span marker a model cites, so what a
panelist sees here it can cite as if it had read the span. Unverified nodes stay out and are
counted, so the reader knows the map holds more than it was shown.
"""

from __future__ import annotations

import json
from typing import Any

from apps.review.analysis.models import GRAPH_TOOL, AnalysisNode, PaperAnalysis
from apps.review.analysis.store import AnalysisStore
from protoneo.sdk import (
    BuiltinTool,
    KernelContext,
    ToolContext,
    ToolResult,
    ToolSpec,
    span_marker,
)

__all__ = ["GraphQueryTool"]

DEFAULT_LIMIT = 20
QUERIES = (
    "overview", "claims_without_support", "methods_evaluation", "baselines", "claim_evidence",
    "entity",
)  # fmt: skip
_EVIDENCE_TYPES = {"result", "metric"}
_EVALUATION_TYPES = {"workload", "metric", "baseline", "result"}


class _Graph:
    """The verified part of one analysis, rendered with the markers of this run's sources."""

    def __init__(self, analysis: PaperAnalysis, seqs: dict[str, int], index: int | None) -> None:
        self.nodes = {n.node_id: n for n in analysis.nodes if n.verified}
        self.hidden = len(analysis.nodes) - len(self.nodes)
        self.edges = [
            e for e in analysis.edges if e.source in self.nodes and e.target in self.nodes
        ]
        self._seqs, self._index = seqs, index
        self.cited: list[str] = []

    def of_type(self, *types: str) -> list[AnalysisNode]:
        return [n for n in self.nodes.values() if n.type in types]

    def view(self, node: AnalysisNode) -> dict[str, Any]:
        evidence = []
        for citation in node.citations:
            seq = self._seqs.get(citation.span_id)
            if citation.verification == "verified" and seq is not None:
                if citation.span_id not in self.cited:
                    self.cited.append(citation.span_id)
                evidence.append({"span": span_marker(seq, self._index), "quote": citation.quote})
        return {
            "node_id": node.node_id, "type": node.type, "label": node.label,
            "detail": node.detail, "page": node.page, "section": node.section,
            "evidence": evidence,
        }  # fmt: skip

    def neighbors(self, node_id: str) -> list[tuple[str, AnalysisNode]]:
        out = [(e.type, self.nodes[e.target]) for e in self.edges if e.source == node_id]
        return out + [(e.type, self.nodes[e.source]) for e in self.edges if e.target == node_id]

    def linked(self, node: AnalysisNode, types: set[str]) -> list[dict[str, Any]]:
        return [
            {"relation": relation, "node": self.view(other)}
            for relation, other in self.neighbors(node.node_id)
            if other.type in types
        ]


def _matches(node: AnalysisNode, target: str) -> bool:
    return not target or target.casefold() in node.label.casefold()


def _overview(graph: _Graph, target: str, limit: int) -> tuple[str, list[dict[str, Any]], int]:
    counts: dict[str, int] = {}
    for node in graph.nodes.values():
        counts[node.type] = counts.get(node.type, 0) + 1
    edges: dict[str, int] = {}
    for edge in graph.edges:
        edges[edge.type] = edges.get(edge.type, 0) + 1
    main = [n for n in graph.of_type("contribution", "claim") if _matches(n, target)]
    summary = (
        f"{len(graph.nodes)} verified nodes and {len(graph.edges)} edges. Nodes by type: "
        f"{json.dumps(dict(sorted(counts.items())))}. Edges by type: "
        f"{json.dumps(dict(sorted(edges.items())))}. Results list contributions and claims."
    )
    return summary, [graph.view(n) for n in main[:limit]], len(main)


def _claims_without_support(
    graph: _Graph, target: str, limit: int
) -> tuple[str, list[dict[str, Any]], int]:
    claims = [n for n in graph.of_type("claim") if _matches(n, target)]
    bare = [n for n in claims if not graph.linked(n, _EVIDENCE_TYPES)]
    summary = (
        f"{len(bare)} of {len(claims)} extracted claims have no edge to a result or metric. "
        "Treat them as places to check in the source. The extraction may have missed the link, "
        "so this is not proof that the source leaves a claim unsupported."
    )
    return summary, [graph.view(n) for n in bare[:limit]], len(bare)


def _methods_evaluation(
    graph: _Graph, target: str, limit: int
) -> tuple[str, list[dict[str, Any]], int]:
    methods = [n for n in graph.of_type("method") if _matches(n, target)]
    rows = [
        {"node": graph.view(n), "evaluation": graph.linked(n, _EVALUATION_TYPES)} for n in methods
    ]
    without = sum(1 for r in rows if not r["evaluation"])
    summary = (
        f"{len(methods)} methods; {without} have no edge to a workload, metric, baseline or result."
    )
    return summary, rows[:limit], len(rows)


def _baselines(graph: _Graph, target: str, limit: int) -> tuple[str, list[dict[str, Any]], int]:
    rows = []
    for node in graph.of_type("baseline"):
        linked = graph.linked(node, {"method", "result"})
        names = [node.label, *(link["node"]["label"] for link in linked)]
        if not target or any(target.casefold() in name.casefold() for name in names):
            rows.append({"node": graph.view(node), "compared_with": linked})
    return f"{len(rows)} baselines.", rows[:limit], len(rows)


def _claim_evidence(
    graph: _Graph, target: str, limit: int
) -> tuple[str, list[dict[str, Any]], int]:
    claims = [n for n in graph.of_type("claim") if _matches(n, target)]
    rows = [{"node": graph.view(n), "evidence": graph.linked(n, _EVIDENCE_TYPES)} for n in claims]
    linked = sum(1 for r in rows if r["evidence"])
    summary = f"{linked} of {len(rows)} claims have an edge to a result or metric."
    return summary, rows[:limit], len(rows)


def _entity(graph: _Graph, target: str, limit: int) -> tuple[str, list[dict[str, Any]], int]:
    if not target:
        raise ValueError("the entity query needs a target label")
    wanted = target.casefold()
    found = [n for n in graph.nodes.values() if n.label.casefold() == wanted]
    found = found or [n for n in graph.nodes.values() if wanted in n.label.casefold()]
    every = {n.type for n in graph.nodes.values()}
    rows = [{"node": graph.view(n), "neighbors": graph.linked(n, every)} for n in found]
    return f"{len(found)} nodes match {target!r}.", rows[:limit], len(found)


_HANDLERS = {
    "overview": _overview,
    "claims_without_support": _claims_without_support,
    "methods_evaluation": _methods_evaluation,
    "baselines": _baselines,
    "claim_evidence": _claim_evidence,
    "entity": _entity,
}


def _unavailable(analysis: PaperAnalysis | None) -> str | None:
    """Why there is no finished analysis to answer from."""
    if analysis is None:
        return "no analysis exists for this source"
    if analysis.status != "done":
        return f"the analysis of this source is {analysis.status}"
    if all(s.status == "skipped" for s in analysis.stages):
        return "the analysis of this source was skipped"
    return None


class GraphQueryTool(BuiltinTool):
    spec = ToolSpec(
        name=GRAPH_TOOL,
        description=(
            "Query the map of the main source extracted at intake: its contributions, claims, "
            "methods, workloads, metrics, baselines, results, limitations and assumptions, and "
            "the edges between them. Every node returned has a quote verified against its span, "
            "with the marker to cite. The map is an extraction, not an assessment; read the "
            "source before relying on it. Queries: overview; claims_without_support; "
            "methods_evaluation; baselines; claim_evidence; entity (needs target)."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "enum": list(QUERIES)},
                "target": {
                    "type": "string",
                    "description": "A label to look up or filter by.",
                },
                "limit": {
                    "type": "integer", "minimum": 1, "maximum": 100, "default": DEFAULT_LIMIT,
                    "description": "Most results to return.",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    )  # fmt: skip

    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx

    def available(self, ctx: ToolContext) -> bool:
        return bool(ctx.source_ids) and super().available(ctx)

    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        source_id = ctx.source_ids[0]
        analysis = await AnalysisStore(self._ctx).get(source_id)
        reason = _unavailable(analysis)
        if analysis is None or reason is not None:
            return _answer({"available": False, "reason": reason}, [])
        spans = await self._ctx.sources.spans(source_id)
        index = None if len(ctx.source_ids) <= 1 else 1
        graph = _Graph(analysis, {s.span_id: s.seq for s in spans}, index)
        target = str(args.get("target", "")).strip()
        summary, results, count = _HANDLERS[args["query"]](
            graph, target, int(args.get("limit", DEFAULT_LIMIT))
        )
        payload = {
            "available": True, "query": args["query"], "summary": summary, "count": count,
            "hidden_unverified": graph.hidden, "results": results,
        }  # fmt: skip
        return _answer(payload, graph.cited)


def _answer(payload: dict[str, Any], spans: list[str]) -> ToolResult:
    return ToolResult(
        content=json.dumps(payload, ensure_ascii=False, sort_keys=True), data=payload, spans=spans
    )
