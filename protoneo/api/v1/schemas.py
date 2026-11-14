"""Response and request bodies of the ``/api/v1`` routes (architecture §16).

Every list endpoint answers with the ``Page`` envelope ``{items, next_cursor}``.
Rows from the store are converted here, so route modules stay thin and the
OpenAPI document names each shape once.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import Path
from pydantic import BaseModel, Field

from protoneo.core.scale import ScaleValue
from protoneo.core.spec import Citation, RunSpec
from protoneo.core.structure import SourceProgress
from protoneo.ledger.cruxes import Crux
from protoneo.ledger.types import LedgerEvent
from protoneo.store import RunRow, SourceRow, TurnRow

__all__ = [
    "Accepted",
    "InterventionRequest",
    "RunId",
    "SourceId",
    "LatexFile",
    "LedgerEntry",
    "LiveRuns",
    "Page",
    "ReportBuild",
    "ReportEdit",
    "ReportRequest",
    "RunDetail",
    "RunOut",
    "RunSummary",
    "SearchHitOut",
    "SourceOut",
    "StanceOut",
    "StateOut",
    "TextSource",
    "TurnDetail",
    "TurnOut",
]


RunId = Annotated[str, Path(alias="id", description="Run id")]
SourceId = Annotated[str, Path(alias="id", description="Source id")]


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None


class Accepted(BaseModel):
    run_id: str
    status: str


# Sources


class SourceOut(BaseModel):
    source_id: str
    workspace_id: str
    kind: str
    title: str
    mime: str
    content_hash: str
    parser: str
    parser_version: str
    status: Literal["pending", "parsing", "ready", "failed"]
    error: str | None
    meta: dict[str, Any]
    created_at: str
    progress: SourceProgress | None = None
    """How far a source in status ``parsing`` has come."""

    @classmethod
    def of(cls, row: SourceRow) -> SourceOut:
        fields = {k: getattr(row, k) for k in cls.model_fields if k != "progress"}
        return cls(**fields, progress=row.meta.get("progress"))


class TextSource(BaseModel):
    """``POST /sources`` with a JSON body: Markdown or plain text given inline."""

    text: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=300)
    mime: Literal["text/markdown", "text/plain"] = "text/markdown"


class AiTextRequest(BaseModel):
    """``POST /ai-text``: text to estimate without storing it as a source."""

    text: str = Field(min_length=1, max_length=500_000)


class SearchHitOut(BaseModel):
    span_id: str
    source_id: str
    seq: int
    kind: str
    score: float
    text: str


class LatexFile(BaseModel):
    path: str
    text: str


# Runs and turns


class RunOut(BaseModel):
    run_id: str
    workspace_id: str
    app: str
    title: str
    spec_hash: str
    status: str
    stop_reason: str | None
    error: str | None
    parent_run_id: str | None
    ensemble_id: str | None
    usage: dict[str, Any]
    created_at: str
    started_at: str | None
    finished_at: str | None

    @classmethod
    def of(cls, row: RunRow) -> RunOut:
        fields = {k: getattr(row, k) for k in cls.model_fields if k != "title"}
        return cls(**fields, title=str(row.spec.get("title", "")))


class LiveRuns(BaseModel):
    """The runs awaiting a human and the runs at work, newest first, one page each.
    Each ``next_cursor`` continues ``GET /runs`` filtered by that status."""

    waiting: Page[RunOut]
    running: Page[RunOut]


class RunSummary(BaseModel):
    step_count: int
    turn_counts: dict[str, int]
    decisions: list[LedgerEvent]


class RunDetail(RunOut):
    spec: RunSpec
    summary: RunSummary


class TurnOut(BaseModel):
    turn_id: str
    step_index: int | None
    participant_id: str
    kind: str
    phase: str
    round: int
    status: str
    attempts: int
    model_requested: str | None
    model_served: str | None
    usage: dict[str, Any]
    latency_ms: int | None
    error: str | None
    created_at: str
    finished_at: str | None

    @classmethod
    def of(cls, row: TurnRow) -> TurnOut:
        return cls(**{k: getattr(row, k) for k in cls.model_fields})


class TurnDetail(TurnOut):
    """A turn with its output and its prompt and transcript artifacts (JSON when stored so)."""

    request_hash: str | None
    output: Any
    violations: Any
    prompt: Any
    transcript: Any
    task: dict[str, Any] | None = None
    """What the turn asks of the human, while it is ``awaiting_human``."""


class InterventionRequest(BaseModel):
    """A human chair's note, question, challenge or answer added to a running deliberation.

    ``participant_id`` names the human speaking; without it the run's chair speaks.
    A challenge ``targets`` the events it disputes, and an answer the question it answers;
    ``addressed_to`` makes it an open item for those participants on the protocol's next
    step. ``citations`` anchor it to source passages; each quote is verified.
    """

    text: str = Field(min_length=1)
    addressed_to: list[str] = []
    kind: Literal["note", "question", "challenge", "answer"] = "note"
    targets: list[str] = []
    citations: list[Citation] = []
    participant_id: str | None = None


# Ledger and state


class LedgerEntry(LedgerEvent):
    """A ledger event with its standing as of the query's ``as_of``."""

    valid: bool
    trusted: bool
    open: bool


class StanceOut(BaseModel):
    event_id: str
    seq: int
    value: ScaleValue | None
    confidence: float | None


class StateOut(BaseModel):
    """The LedgerState projection: current stances, cruxes and open items."""

    as_of_seq: int
    stances: dict[str, dict[str, StanceOut]]
    """criterion_id -> participant_id -> current stance."""
    cruxes: list[Crux]
    open_items: dict[str, list[str]]
    """participant_id -> event ids of open challenges, questions and corrections."""


class LabelsOut(BaseModel):
    """The labels each participant's view gives the others, such as ``Panelist A``.

    Labels are drawn per viewer, so ``Panelist A`` in one participant's text and
    in another's may be different participants.
    """

    viewers: dict[str, dict[str, str]]
    """viewer participant_id -> label -> participant_id, the viewer itself left out."""


# Reports


class ReportRequest(BaseModel):
    template_id: str = Field(min_length=1)


class ReportBuild(BaseModel):
    """A report build started in the background. Follow ``report_section_done`` events."""

    run_id: str
    template_id: str
    status: Literal["building"] = "building"
    previous_report_id: str | None


class ReportEdit(BaseModel):
    """A human revision: bound structured fields by dotted path, and section bodies."""

    structured: dict[str, Any] = {}
    sections: dict[str, str] = {}
    edited_by: str = Field(default="user", min_length=1)
