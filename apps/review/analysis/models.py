"""The paper analysis record: typed nodes and edges anchored to source spans (D-27)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

__all__ = [
    "AnalysisCitation",
    "AnalysisEdge",
    "AnalysisNode",
    "AnalysisStage",
    "EdgeType",
    "NodeType",
    "PaperAnalysis",
    "StageId",
]


NodeType = Literal[
    "contribution", "claim", "method", "workload", "metric", "baseline", "result", "limitation",
    "assumption",
]  # fmt: skip
EdgeType = Literal[
    "supports", "evaluated_on", "measured_by", "compared_to", "produces", "limits", "assumes"
]
StageId = Literal["claims", "graph"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AnalysisCitation(_Model):
    span_id: str
    quote: str
    verification: Literal["verified", "unverified"]


class AnalysisNode(_Model):
    node_id: str
    type: NodeType
    label: str
    detail: str = ""
    citations: list[AnalysisCitation]
    verified: bool
    """True when at least one citation verified."""
    page: int | None
    section: str | None


class AnalysisEdge(_Model):
    source: str
    target: str
    type: EdgeType


class AnalysisStage(_Model):
    id: StageId
    label: str
    status: Literal["pending", "running", "done", "failed", "skipped"]
    detail: str | None = None
    seconds: float | None = None


class PaperAnalysis(_Model):
    source_id: str
    status: Literal["none", "waiting", "running", "done", "failed"]
    version: int
    """How many builds this row has started: 0 before the first, up one per rebuild."""
    contract: str | None = None
    """``contract_version`` of the prompts and schemas this row was built under."""
    model: str | None
    stages: list[AnalysisStage]
    nodes: list[AnalysisNode]
    edges: list[AnalysisEdge]
    dropped: int = 0
    """Model items discarded (unknown span, malformed, unknown edge endpoint)."""
    usage: dict[str, Any]
    error: str | None
    created_at: str | None
    finished_at: str | None
    aids_cache: dict[str, str] | None = None
    """Versioned artifact pointer for the rechecked claim-to-evidence view."""
