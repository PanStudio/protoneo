"""A scripted runtime for protocol tests: build states, run steps, append ledger events."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from protoneo.core.spec import RunSpec
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent
from protoneo.protocols.base import Protocol, Step, Stop
from protoneo.protocols.registry import default_registry
from protoneo.protocols.state import RunState, StepSummary, TurnSummary

T0 = datetime(2026, 1, 1, tzinfo=UTC)
FIVE = {"kind": "numeric", "min": 1, "max": 5, "step": 1}


def ev(seq: int, kind: str, speaker: str, *targets: str, **kw: Any) -> LedgerEvent:
    kw.setdefault("verification", "not_applicable")
    return LedgerEvent(
        run_id="r1", seq=seq, event_id=f"e{seq}", local_id=f"l{seq}", kind=kind,
        speaker=speaker, targets=list(targets), created_at=T0, **kw,
    )  # fmt: skip


def stance(seq: int, who: str, value: Any, crit: str = "c1", text: str = "") -> LedgerEvent:
    return ev(seq, "stance", who, criterion_id=crit, value=value, text=text)


def person(pid: str, *caps: str, **tags: str) -> dict[str, Any]:
    return {
        "participant_id": pid, "kind": "human", "role": "r", "capabilities": list(caps),
        "tags": tags,
    }  # fmt: skip


def build(
    protocol: str,
    participants: list[dict[str, Any]],
    events: list[LedgerEvent],
    *,
    criteria: list[dict[str, Any]] | None = None,
    seed: int = 0,
    **params: Any,
) -> tuple[Protocol, Any, RunState]:
    spec = RunSpec.model_validate(
        {
            "app": "t",
            "policy": "p",
            "protocol": {"name": protocol, "params": params},
            "participants": participants,
            "criteria": criteria
            if criteria is not None
            else [{"criterion_id": "c1", "title": "C", "scale": FIVE}],
            "seed": seed,
        }
    )
    judges = [p["participant_id"] for p in participants if "adjudicate" in p["capabilities"]]
    proto, parsed = default_registry().build(spec.protocol)
    state = RunState(run_id="r1", spec=spec, ledger=reduce(events, adjudicators=judges))
    return proto, parsed, state


def execute(
    state: RunState, step: Step | Stop, new: list[LedgerEvent], status: str = "accepted"
) -> RunState:
    """Record ``step``, finish its turns with ``status`` and append ``new`` to the ledger."""
    assert isinstance(step, Step), step
    index = state.next_step_index
    turns = dict(state.turns)
    for r in step.requests:
        turns[r.turn_id] = TurnSummary(
            turn_id=r.turn_id, participant_id=r.participant_id, kind=r.kind, phase=r.phase,
            round=r.round, step_index=index, status=status,  # type: ignore[arg-type]
        )  # fmt: skip
    summary = StepSummary(
        step_index=index, protocol_path=step.protocol_path, as_of_seq=state.ledger.seq,
        status="completed", turn_ids=[r.turn_id for r in step.requests],
    )  # fmt: skip
    return state.model_copy(
        update={
            "ledger": reduce([*state.ledger.events, *new], adjudicators=state.ledger.adjudicators),
            "turns": turns,
            "steps": [*state.steps, summary],
            "next_step_index": index + 1,
        }
    )


def speakers(result: Step | Stop) -> list[str]:
    assert isinstance(result, Step), result
    return [r.participant_id for r in result.requests]
