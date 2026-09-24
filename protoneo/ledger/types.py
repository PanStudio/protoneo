"""Ledger event kinds and the event models (architecture §6.1).

A ``LedgerEventDraft`` is what a policy interprets out of one turn. The kernel
validates it, verifies its citations and commits it as a ``LedgerEvent`` with a
run-wide sequence number. ``tags`` and ``ext`` belong to apps and stay opaque
here, except for ``ext["outcome"]`` on rulings and ``ext["method"]`` on
decisions, which the kernel reads.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from protoneo.core.scale import ScaleValue
from protoneo.core.spec import Citation

__all__ = [
    "ITEM_KINDS",
    "SUBSTANTIVE_KINDS",
    "TRUSTED_VERIFICATIONS",
    "EventKind",
    "LedgerEvent",
    "LedgerEventDraft",
    "RulingOutcome",
    "Verification",
]

EventKind = Literal[
    "claim",
    "evidence",
    "support",
    "challenge",
    "question",
    "answer",
    "concession",
    "retract",
    "correction",
    "stance",
    "ruling",
    "decision",
    "note",
]
Verification = Literal["verified", "partially_verified", "unverified", "uncited", "not_applicable"]
RulingOutcome = Literal["upheld", "overturned", "unresolved"]

ITEM_KINDS: frozenset[str] = frozenset({"challenge", "question", "correction"})
"""Kinds that stay open until an addressee answers or concedes, a ruling lands, or a retract."""

SUBSTANTIVE_KINDS: frozenset[str] = frozenset(
    {"claim", "evidence", "challenge", "correction", "answer"}
)
"""Kinds that are ``uncited`` when they carry no citations (§8.7)."""

TRUSTED_VERIFICATIONS: frozenset[str] = frozenset({"verified", "not_applicable"})
"""Verification states that make a valid event trusted on its own (§6.2)."""


class LedgerEventDraft(BaseModel):
    """One event as interpreted from a turn, before the kernel commits it.

    ``targets`` hold committed event IDs or local IDs from the same turn.
    ``addressed_to`` holds participant IDs, already resolved from view labels.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    local_id: str = Field(min_length=1)
    kind: EventKind
    targets: list[str] = []
    addressed_to: list[str] = []
    criterion_id: str | None = None
    text: str = ""
    value: ScaleValue | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    citations: list[Citation] = []
    tags: list[str] = []
    ext: dict[str, Any] = {}


class LedgerEvent(LedgerEventDraft):
    """A committed event. ``event_id`` is always ``f"e{seq}"``; targets are event IDs."""

    run_id: str
    seq: int = Field(ge=1)
    event_id: str
    turn_id: str | None = None
    speaker: str = Field(min_length=1)
    verification: Verification
    created_at: datetime

    @model_validator(mode="after")
    def _event_id_matches_seq(self) -> Self:
        if self.event_id != f"e{self.seq}":
            raise ValueError(f"event_id {self.event_id!r} must be 'e{self.seq}'")
        return self
