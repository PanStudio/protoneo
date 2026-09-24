"""What one executed turn produced, ready for the runtime to commit in one transaction (I-4).

The executor never writes to the store. It returns a ``TurnOutcome`` holding
the turn row data, the prompt and transcript artifact bytes, and the accepted
events as ``PendingEvent`` objects without sequence numbers. The runtime
calls ``to_ledger_rows`` inside its commit transaction with ``start_seq`` set
to one past the transaction's current maximum. ``LedgerGateway.append``
assigns the same contiguous ``seq`` and ``event_id`` values, so same-turn
targets rewritten here point at the right rows.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from protoneo.core.turns import TurnKind
from protoneo.ledger.types import LedgerEventDraft, Verification
from protoneo.store import LedgerRow

__all__ = ["PendingEvent", "TurnOutcome", "TurnStatus"]

TurnStatus = Literal["accepted", "failed"]


class PendingEvent(LedgerEventDraft):
    """A validated, verified and resolved draft. ``targets`` may still hold same-turn local IDs."""

    speaker: str = Field(min_length=1)
    verification: Verification
    turn_id: str


class TurnOutcome(BaseModel):
    """The result of ``TurnExecutor.execute``. ``step_index`` is left to the runtime."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    turn_id: str
    participant_id: str
    kind: TurnKind
    phase: str
    round: int
    step_index: int | None = None
    status: TurnStatus
    attempts: int = Field(ge=0)
    request_hash: str
    model_requested: str
    model_served: str | None = None
    usage: dict[str, Any] = Field(default_factory=dict)
    latency_ms: int = 0
    output: dict[str, Any] | None = None
    violations: list[str] = Field(default_factory=list)
    error: str | None = None
    prompt: bytes
    """Canonical JSON of the first attempt's messages."""
    transcript: bytes
    """Canonical JSON list of every model call, tool call and attempt verdict."""
    events: list[PendingEvent] = Field(default_factory=list)

    def to_ledger_rows(self, start_seq: int, run_id: str) -> list[LedgerRow]:
        """Ledger rows for ``events`` with ``seq`` from ``start_seq`` and local targets resolved."""
        if start_seq < 1:
            raise ValueError(f"start_seq must be at least 1, not {start_seq}")
        ids = {ev.local_id: f"e{start_seq + i}" for i, ev in enumerate(self.events)}
        return [
            LedgerRow(
                run_id=run_id,
                seq=start_seq + i,
                event_id=f"e{start_seq + i}",
                turn_id=ev.turn_id,
                speaker=ev.speaker,
                kind=ev.kind,
                criterion_id=ev.criterion_id,
                targets=[ids.get(t, t) for t in ev.targets],
                addressed_to=list(ev.addressed_to),
                text=ev.text,
                value=ev.value,
                confidence=ev.confidence,
                citations=[c.model_dump(mode="json") for c in ev.citations],
                verification=ev.verification,
                tags=list(ev.tags),
                ext=dict(ev.ext),
            )
            for i, ev in enumerate(self.events)
        ]
