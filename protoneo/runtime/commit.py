"""Transactional writes of the step loop (I-4).

``commit_turn`` writes everything one turn produced in a single transaction:
prompt and transcript artifacts, the final turn row, its ledger rows, the run
usage and the ``turn_accepted``/``turn_failed`` and ``ledger_appended``
events. Any failure rolls all of it back, so a turn is either fully recorded
or still pending for the resume path. The other helpers write step and turn
bookkeeping and the kernel's closing decisions.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from protoneo.core.canonical import to_plain
from protoneo.core.clock import now_iso
from protoneo.core.events import (
    LEDGER_APPENDED,
    STEP_STARTED,
    TURN_ACCEPTED,
    TURN_FAILED,
    TURN_STARTED,
)
from protoneo.core.spec import Usage
from protoneo.core.turns import TurnRequest
from protoneo.ledger.types import LedgerEvent, LedgerEventDraft
from protoneo.participants.outcome import TurnOutcome
from protoneo.runtime.budget import BudgetGate, usage_from_tokens
from protoneo.runtime.events import EventService, EventTx
from protoneo.store import LedgerRow, StepRow, Store, TurnRow

__all__ = [
    "SYSTEM_SPEAKER",
    "commit_system_events",
    "commit_turn",
    "commit_turn_error",
    "event_from_row",
    "insert_step",
    "set_turn_status",
    "system_rows",
]

SYSTEM_SPEAKER = "system"
PROMPT_MIME = "application/json"
TRANSCRIPT_MIME = "application/json"


def event_from_row(row: LedgerRow) -> LedgerEvent:
    """A committed ledger row as a ``LedgerEvent``. The row's event id is its local id."""
    return LedgerEvent.model_validate(
        {
            "local_id": row.event_id,
            "kind": row.kind,
            "targets": row.targets,
            "addressed_to": row.addressed_to,
            "criterion_id": row.criterion_id,
            "text": row.text,
            "value": row.value,
            "confidence": row.confidence,
            "citations": row.citations,
            "tags": row.tags,
            "ext": row.ext,
            "run_id": row.run_id,
            "seq": row.seq,
            "event_id": row.event_id,
            "turn_id": row.turn_id,
            "speaker": row.speaker,
            "verification": row.verification,
            "created_at": row.created_at,
        }
    )


def system_rows(drafts: Sequence[LedgerEventDraft]) -> list[LedgerRow]:
    """Kernel-authored drafts (aggregate decisions) as ledger rows spoken by ``system``."""
    return [
        LedgerRow(
            turn_id=None,
            speaker=SYSTEM_SPEAKER,
            kind=d.kind,
            criterion_id=d.criterion_id,
            targets=list(d.targets),
            addressed_to=list(d.addressed_to),
            text=d.text,
            value=to_plain(d.value),
            confidence=d.confidence,
            citations=[to_plain(c) for c in d.citations],
            verification="not_applicable",
            tags=list(d.tags),
            ext=to_plain(d.ext),
        )
        for d in drafts
    ]


def _turn_row(run_id: str, step_index: int | None, req: TurnRequest, **fields: Any) -> TurnRow:
    return TurnRow(
        run_id=run_id,
        turn_id=req.turn_id,
        step_index=step_index,
        participant_id=req.participant_id,
        kind=req.kind.value,
        phase=req.phase,
        round=req.round,
        created_at=now_iso(),
        **fields,
    )


async def insert_step(
    events: EventService,
    store: Store,
    run_id: str,
    step_index: int,
    requests: Sequence[TurnRequest],
    *,
    protocol_path: str,
    as_of_seq: int,
    human_wait: str = "block",
    human_deadline: str | None = None,
) -> None:
    """The step row (status ``running``) and one pending turn row per request."""
    plan = [to_plain(r) for r in requests]
    async with events.tx() as etx:
        await store.steps.insert(
            etx.tx,
            StepRow(
                run_id=run_id,
                step_index=step_index,
                protocol_path=protocol_path,
                as_of_seq=as_of_seq,
                plan=plan,
                status="running",
                created_at=now_iso(),
                human_wait=human_wait,
                human_deadline=human_deadline,
            ),
        )
        for req in requests:
            await store.turns.insert(etx.tx, _turn_row(run_id, step_index, req))
        await etx.emit(
            run_id,
            STEP_STARTED,
            {
                "step_index": step_index,
                "protocol_path": protocol_path,
                "as_of_seq": as_of_seq,
                "turn_ids": [r.turn_id for r in requests],
            },
        )
        for req in requests:
            await etx.emit(run_id, TURN_STARTED, _turn_data(req, step_index))


async def set_turn_status(
    store: Store, run_id: str, step_index: int, req: TurnRequest, status: str
) -> None:
    """Move a turn to ``running``, ``awaiting_human`` or ``skipped`` without its results."""
    finished = now_iso() if status == "skipped" else None
    async with store.tx() as tx:
        await store.turns.upsert(
            tx, _turn_row(run_id, step_index, req, status=status, finished_at=finished)
        )


def _turn_data(req: TurnRequest, step_index: int | None) -> dict[str, Any]:
    return {
        "turn_id": req.turn_id,
        "participant_id": req.participant_id,
        "kind": req.kind.value,
        "phase": req.phase,
        "round": req.round,
        "step_index": step_index,
    }


async def commit_turn(
    events: EventService,
    store: Store,
    run_id: str,
    step_index: int | None,
    req: TurnRequest,
    outcome: TurnOutcome,
    gate: BudgetGate,
) -> list[LedgerRow]:
    """Record one executed turn atomically (I-4). Returns the stored ledger rows."""
    async with events.tx() as etx:
        tx = etx.tx
        prompt_id = await store.artifacts.put(tx, outcome.prompt, PROMPT_MIME)
        transcript_id = await store.artifacts.put(tx, outcome.transcript, TRANSCRIPT_MIME)
        row = _turn_row(
            run_id,
            step_index,
            req,
            status=outcome.status,
            attempts=outcome.attempts,
            request_hash=outcome.request_hash,
            prompt_artifact=prompt_id,
            transcript_artifact=transcript_id,
            output=outcome.output,
            violations=list(outcome.violations),
            model_requested=outcome.model_requested,
            model_served=outcome.model_served,
            usage=dict(outcome.usage),
            latency_ms=outcome.latency_ms,
            error=outcome.error,
            finished_at=now_iso(),
        )
        await store.turns.upsert(tx, row)
        start = await store.ledger.max_seq_in_tx(tx, run_id) + 1
        stored = await store.ledger.append(tx, run_id, outcome.to_ledger_rows(start, run_id))
        await _add_usage(etx, store, run_id, gate, usage_from_tokens(row.usage, row.latency_ms))
        data = _turn_data(req, step_index) | {
            "status": outcome.status,
            "attempts": outcome.attempts,
            "violations": list(outcome.violations),
            "error": outcome.error,
        }
        await etx.emit(run_id, TURN_ACCEPTED if outcome.status == "accepted" else TURN_FAILED, data)
        await _emit_appended(etx, run_id, req.turn_id, stored)
    return stored


async def commit_turn_error(
    events: EventService,
    store: Store,
    run_id: str,
    step_index: int,
    req: TurnRequest,
    error: str,
    gate: BudgetGate,
) -> None:
    """Record a turn whose executor raised instead of returning an outcome."""
    async with events.tx() as etx:
        await store.turns.upsert(
            etx.tx,
            _turn_row(run_id, step_index, req, status="failed", error=error, finished_at=now_iso()),
        )
        await _add_usage(etx, store, run_id, gate, Usage(turns=1))
        data = _turn_data(req, step_index) | {"status": "failed", "error": error}
        await etx.emit(run_id, TURN_FAILED, data)


async def commit_system_events(
    etx: EventTx, store: Store, run_id: str, drafts: Sequence[LedgerEventDraft]
) -> list[LedgerRow]:
    """Append kernel decisions inside the caller's transaction."""
    stored = await store.ledger.append(etx.tx, run_id, system_rows(drafts))
    await _emit_appended(etx, run_id, None, stored)
    return stored


async def _add_usage(
    etx: EventTx, store: Store, run_id: str, gate: BudgetGate, delta: Usage
) -> None:
    # Commits are serialized by the writer lock, so the gate's running total
    # is exact; a failed commit fails the run, which rebuilds usage from the store.
    gate.usage = gate.usage.plus(delta)
    await store.runs.update_usage(etx.tx, run_id, gate.usage.model_dump())


async def _emit_appended(
    etx: EventTx, run_id: str, turn_id: str | None, stored: Sequence[LedgerRow]
) -> None:
    if not stored:
        return
    await etx.emit(
        run_id,
        LEDGER_APPENDED,
        {
            "turn_id": turn_id,
            "from_seq": stored[0].seq,
            "to_seq": stored[-1].seq,
            "event_ids": [r.event_id for r in stored],
        },
    )
