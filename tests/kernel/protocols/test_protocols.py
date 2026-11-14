"""Built-in protocols driven by a fake state machine, plus turn IDs, sub-states and the registry."""

from __future__ import annotations

from typing import Any

import pytest

from protoneo.core.errors import NotFound, ValidationFailed
from protoneo.core.spec import ProtocolSpec, RunSpec
from protoneo.ledger.state import LedgerState
from protoneo.protocols.base import Step, Stop, TurnKind, make_turn_id
from protoneo.protocols.registry import default_registry
from protoneo.protocols.state import RunState, StepSummary, TurnSummary


def _person(pid: str, *caps: str) -> dict[str, Any]:
    return {"participant_id": pid, "kind": "human", "role": "r", "capabilities": list(caps)}


def _run(protocol: dict[str, Any], *extra: dict[str, Any]) -> tuple[Any, Any, RunState]:
    spec = RunSpec.model_validate(
        {
            "app": "t",
            "policy": "p",
            "protocol": protocol,
            "participants": [_person("a", "assess"), _person("b", "assess"), *extra],
            "criteria": [{"criterion_id": "c1", "title": "C", "scale": {"kind": "boolean"}}],
        }
    )
    proto, params = default_registry().build(spec.protocol)
    return proto, params, RunState(run_id="r1", spec=spec, ledger=LedgerState())


def _execute(state: RunState, step: Step, status: str = "accepted") -> RunState:
    """The fake runtime: record the step and finish every turn with ``status``."""
    index = state.next_step_index
    turns = dict(state.turns)
    for r in step.requests:
        turns[r.turn_id] = TurnSummary(
            turn_id=r.turn_id,
            participant_id=r.participant_id,
            kind=r.kind,
            phase=r.phase,
            round=r.round,
            step_index=index,
            status=status,  # type: ignore[arg-type]
        )
    summary = StepSummary(
        step_index=index,
        protocol_path=step.protocol_path,
        as_of_seq=state.ledger.seq,
        status="completed",
        turn_ids=[r.turn_id for r in step.requests],
    )
    return RunState(
        run_id=state.run_id,
        spec=state.spec,
        ledger=state.ledger,
        turns=turns,
        steps=[*state.steps, summary],
    )


SEQ = {"name": "sequence", "params": {"phases": [{"name": "independent"}, {"name": "synthesize"}]}}


def test_sequence_independent_then_synthesize() -> None:
    proto, params, state = _run(SEQ, _person("s", "synthesize"))

    first = proto.next(state, params)
    assert isinstance(first, Step)
    assert [(r.participant_id, r.kind, r.visibility) for r in first.requests] == [
        ("a", TurnKind.ASSESS, "blind"),
        ("b", TurnKind.ASSESS, "blind"),
    ]
    assert first.protocol_path == "sequence/0:independent"
    assert first.requests[0].turn_id == make_turn_id("r1", 0, "a", "assess")
    assert [(a.kind, a.ref) for a in first.requests[0].agenda] == [("criterion", "c1")]
    state = _execute(state, first)

    second = proto.next(state, params)
    assert isinstance(second, Step)
    assert [(r.participant_id, r.kind) for r in second.requests] == [("s", TurnKind.SYNTHESIZE)]
    assert second.protocol_path == "sequence/1:synthesize"
    assert second.requests[0].turn_id == make_turn_id("r1", 1, "s", "synthesize")
    state = _execute(state, second)

    assert proto.next(state, params) == Stop(
        reason="completed", detail="independent:completed; synthesize:completed"
    )


def test_sequence_propagates_quorum_failure() -> None:
    proto, params, state = _run(SEQ, _person("s", "synthesize"))
    step = proto.next(state, params)
    assert isinstance(step, Step)
    stop = proto.next(_execute(state, step, "failed"), params)
    assert isinstance(stop, Stop) and stop.reason == "quorum_failed"
    assert stop.detail.startswith("independent:quorum_failed (0 of 2 turns accepted")


def test_independent_quorum() -> None:
    proto, params, state = _run({"name": "independent", "params": {"quorum": 1}})
    step = proto.next(state, params)
    assert isinstance(step, Step) and step.protocol_path == "independent"
    state = _execute(state, step, "failed")
    assert proto.next(state, params).reason == "quorum_failed"  # type: ignore[union-attr]
    first = step.requests[0].turn_id
    turns = {**state.turns, first: state.turns[first].model_copy(update={"status": "accepted"})}
    assert proto.next(state.model_copy(update={"turns": turns}), params) == Stop(reason="completed")


def test_vote_uses_anonymized_view() -> None:
    proto, params, state = _run({"name": "vote"})
    step = proto.next(state, params)
    assert isinstance(step, Step)
    assert {(r.kind, r.visibility) for r in step.requests} == {(TurnKind.VOTE, "anonymized")}


def test_synthesize_needs_one_synthesizer() -> None:
    proto, params, state = _run({"name": "synthesize"})
    with pytest.raises(ValidationFailed):
        proto.next(state, params)


def test_for_path_keeps_own_steps_and_global_index() -> None:
    proto, params, state = _run(SEQ, _person("s", "synthesize"))
    step = proto.next(state, params)
    assert isinstance(step, Step)
    state = _execute(state, step)
    sub = state.for_path("sequence/1:synthesize")
    assert sub.steps == [] and sub.turns == {} and sub.next_step_index == 1
    assert state.for_path("sequence/0:independent").steps == state.steps
    assert state.for_path("sequence/0:indep").steps == []


def test_registry_rejects_unknown_protocols_and_params() -> None:
    registry = default_registry()
    with pytest.raises(NotFound):
        registry.get("nope")
    with pytest.raises(ValidationFailed):
        registry.build(ProtocolSpec(name="independent", params={"quorum": 0}))
    with pytest.raises(NotFound):
        registry.build(ProtocolSpec(name="sequence", params={"phases": [{"name": "nope"}]}))


def _ai(pid: str, *caps: str) -> dict[str, Any]:
    return _person(pid, *caps) | {"kind": "ai", "model": "m/x"}


def test_independent_retries_a_failed_model_seat_once() -> None:
    proto, params, state = _run({"name": "independent"}, _ai("m", "assess"))
    first = proto.next(state, params)
    assert isinstance(first, Step)
    state = _execute(state, first)
    failed = make_turn_id("r1", 0, "m", "assess")
    turns = {**state.turns, failed: state.turns[failed].model_copy(update={"status": "failed"})}
    state = state.model_copy(update={"turns": turns})

    retry = proto.next(state, params)
    assert isinstance(retry, Step)
    # Only the failed model seat goes again, still blind; the humans keep their turns.
    assert [(r.participant_id, r.visibility) for r in retry.requests] == [("m", "blind")]
    assert retry.requests[0].turn_id == make_turn_id("r1", 1, "m", "assess")
    assert proto.next(_execute(state, retry), params) == Stop(reason="completed")
    assert proto.next(_execute(state, retry, "failed"), params) == Stop(
        reason="quorum_failed", detail="2 of 3 turns accepted, 3 needed"
    )


def test_independent_retries_are_bounded_and_skip_humans() -> None:
    spec = {"name": "independent", "params": {"retries": 0}}
    proto, params, state = _run(spec, _ai("m", "assess"))
    first = proto.next(state, params)
    assert isinstance(first, Step)
    assert proto.next(_execute(state, first, "failed"), params).reason == "quorum_failed"  # type: ignore[union-attr]
    proto, params, state = _run({"name": "independent"})
    first = proto.next(state, params)
    assert isinstance(first, Step)
    assert proto.next(_execute(state, first, "failed"), params).reason == "quorum_failed"  # type: ignore[union-attr]
