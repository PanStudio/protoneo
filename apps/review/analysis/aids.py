"""A claim-to-evidence view of the saved analysis, not a new shared interpretation."""

from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import BaseModel, ConfigDict

from apps.review.analysis.models import AnalysisNode, NodeType, PaperAnalysis
from apps.review.analysis.store import AnalysisStore, empty_analysis
from protoneo.sdk import (
    Citation,
    KernelContext,
    Span,
    SpanLookup,
    event_verification,
    unsupported_numbers,
    verify_citations,
)


class EvidenceNode(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    node_id: str
    type: NodeType
    label: str
    detail: str
    citations: list[Citation]
    verification: Literal[
        "verified", "partially_verified", "unverified", "uncited", "not_applicable"
    ]
    unsupported_numbers: list[str]
    interpretation: Literal["unverified"] = "unverified"
    """Quote matches do not establish that the interpretation follows."""


class ClaimSupport(BaseModel):
    node: EvidenceNode
    relation: Literal["supports"] = "supports"
    verification: Literal["unverified"] = "unverified"
    """The graph's support edge has no independent evidence contract."""


class ClaimEvidence(BaseModel):
    claim: EvidenceNode
    evidence: list[ClaimSupport]


class ClaimEvidenceMap(BaseModel):
    source_id: str
    analysis_version: int
    status: Literal["none", "waiting", "running", "done", "failed"]
    claims: list[ClaimEvidence]
    limitations: list[str]
    error: str | None = None


class ClaimEvidencePage(ClaimEvidenceMap):
    total: int
    offset: int
    limit: int
    next_offset: int | None = None


def _node(node: AnalysisNode, lookup: SpanLookup) -> EvidenceNode:
    checked = verify_citations(
        [Citation(span_id=c.span_id, quote=c.quote) for c in node.citations], lookup
    )
    quotes = [c.quote for c in checked if c.status == "verified"]
    missing = unsupported_numbers(f"{node.label}\n{node.detail}", quotes)
    return EvidenceNode(
        node_id=node.node_id,
        type=node.type,
        label=node.label,
        detail=node.detail,
        citations=checked,
        verification=event_verification("claim", checked),
        unsupported_numbers=missing,
    )


def build_claim_map(analysis: PaperAnalysis, spans: list[Span]) -> ClaimEvidenceMap:
    lookup = SpanLookup(spans)
    nodes = {n.node_id: n for n in analysis.nodes}
    checked: dict[str, EvidenceNode] = {}

    def node(node_id: str) -> EvidenceNode:
        if node_id not in checked:
            checked[node_id] = _node(nodes[node_id], lookup)
        return checked[node_id]

    claims = []
    for claim in analysis.nodes:
        if claim.type not in ("claim", "contribution"):
            continue
        support_ids = dict.fromkeys(
            edge.source
            for edge in analysis.edges
            if edge.type == "supports" and edge.target == claim.node_id and edge.source in nodes
        )
        claims.append(
            ClaimEvidence(
                claim=node(claim.node_id),
                evidence=[ClaimSupport(node=node(sid)) for sid in support_ids],
            )
        )
    return ClaimEvidenceMap(
        source_id=analysis.source_id,
        analysis_version=analysis.version,
        status=analysis.status,
        claims=claims,
        error=analysis.error,
        limitations=[
            "Quotes are rechecked against the parsed paper; interpretation remains unverified.",
            "Support links are machine extractions, not verified entailments.",
            "No linked evidence means none was extracted, not that the paper has no evidence.",
            "Number checks do not validate units, arithmetic or experimental comparisons.",
        ],
    )


class ClaimMapService:
    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._store = AnalysisStore(ctx)

    async def get(self, source_id: str) -> ClaimEvidenceMap:
        aids = await self._ctx.sources.aids(source_id)
        analysis = await self._store.get(source_id) or empty_analysis(source_id)
        identity = analysis.model_dump_json(exclude={"aids_cache"})
        # Bump the version when the quote or number checks change, so stored maps are rechecked.
        key = hashlib.sha256(f"claim-map-3:{aids.parsed_hash}:{identity}".encode()).hexdigest()
        if analysis.aids_cache is not None and analysis.aids_cache.get("key") == key:
            raw = await self._ctx.store.artifacts.get(analysis.aids_cache["artifact"])
            return ClaimEvidenceMap.model_validate_json(raw)
        result = build_claim_map(analysis, await self._ctx.sources.spans(source_id))
        if analysis.status == "done":
            async with self._ctx.store.tx() as tx:
                artifact = await self._ctx.store.artifacts.put(
                    tx, result.model_dump_json().encode(), "application/json"
                )
                await self._store.cache_aids(tx, analysis, key, artifact)
        return result
