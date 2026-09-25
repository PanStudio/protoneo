"""``moderated_debate`` scheduling over scripted ledgers (§7.2)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from protoneo.core.spec import RunSpec
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent
from protoneo.protocols.base import Step, Stop, TurnKind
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


def stance(seq: int, who: str, value: int) -> LedgerEvent:
    return ev(seq, "stance", who, criterion_id="c1", value=value)


def _person(pid: str, *caps: str) -> dict[str, Any]:
    return {"participant_id": pid, "kind": "human", "role": "r", "capabilities": list(caps)}


def _run(
    events: list[LedgerEvent], pids: str = "abc", seed: int = 0, **params: Any
) -> tuple[Any, Any, RunState]:
    spec = RunSpec.model_validate(
        {
            "app": "t",
            "policy": "p",
            "protocol": {"name": "moderated_debate", "params": params},
            "participants": [
                *(_person(p, "assess", "respond") for p in pids),
                _person("s", "synthesize"),
            ],
            "criteria": [{"criterion_id": "c1", "title": "C", "scale": FIVE}],
            "seed": seed,
        }
    )
    proto, parsed = default_registry().build(spec.protocol)
    return proto, parsed, RunState(run_id="r1", spec=spec, ledger=reduce(events))


def _execute(
    state: RunState, step: Step, new: list[LedgerEvent], status: str = "accepted"
) -> RunState:
    """The fake runtime: record the step, finish its turns and append ``new`` to the ledger."""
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
            "ledger": reduce([*state.ledger.events, *new]),
            "turns": turns,
            "steps": [*state.steps, summary],
            "next_step_index": index + 1,
        }
    )


def _speakers(result: Step | Stop) -> list[str]:
    assert isinstance(result, Step), result
    return [r.participant_id for r in result.requests]


def test_no_cruxes_and_no_open_items_is_consensus() -> None:
    for events in ([], [stance(1, "a", 3), stance(2, "b", 3), stance(3, "c", 3)]):
        proto, params, state = _run(events)
        assert proto.next(state, params) == Stop(reason="consensus")


def test_single_open_challenge_schedules_only_its_addressee() -> None:
    events = [ev(1, "claim", "a", text="x"), ev(2, "challenge", "b", "e1", addressed_to=["a"])]
    proto, params, state = _run(events)
    step = proto.next(state, params)
    assert _speakers(step) == ["a"]
    [req] = step.requests  # type: ignore[union-attr]
    assert (req.kind, req.phase, req.round) == (TurnKind.RESPOND, "debate", 1)
    assert (req.visibility, req.require_basis_for_change) == ("anonymized", True)
    assert req.protocol_path == "moderated_debate" and req.instructions
    assert [(i.kind, i.ref) for i in req.agenda] == [("event", "e2"), ("event", "e1")]


def test_both_numeric_extremes_are_scheduled() -> None:
    proto, params, state = _run(
        [stance(1, "a", 1), stance(2, "b", 5), stance(3, "c", 3)], require_basis_for_change=False
    )
    step = proto.next(state, params)
    assert _speakers(step) == ["a", "b"]
    for req in step.requests:  # type: ignore[union-attr]
        assert [(i.kind, i.ref, i.note) for i in req.agenda] == [
            ("criterion", "c1", "crux spread=1.00")
        ]
        assert req.require_basis_for_change is False


def test_unchanged_ledger_for_patience_steps_is_stalemate() -> None:
    split = [stance(1, "a", 1), stance(2, "b", 5)]
    proto, params, state = _run(split)
    state = _execute(state, proto.next(state, params), [stance(3, "a", 1)])
    assert proto.next(state, params) == Stop(
        reason="stalemate", detail="no stance change or new dispute for 1 step(s)"
    )

    # An open challenge keeps "a" on the agenda, so only patience ends the debate.
    disputed = [ev(1, "claim", "a", text="x"), ev(2, "challenge", "b", "e1", addressed_to=["a"])]
    proto, params, state = _run(disputed, patience=2)
    state = _execute(state, proto.next(state, params), [])
    step = proto.next(state, params)
    assert _speakers(step) == ["a"] and step.requests[0].round == 2  # type: ignore[union-attr]
    again = ev(3, "challenge", "b", "e1", addressed_to=["a"], text="still wrong")
    state = _execute(state, step, [again])
    assert proto.next(state, params) == Stop(
        reason="stalemate", detail="no stance change or new dispute for 2 step(s)"
    )


def test_only_new_disputes_resolutions_and_changes_are_progress() -> None:
    base = [
        ev(1, "claim", "a", text="x"),
        ev(2, "claim", "a", text="y"),
        stance(3, "a", 3),
        ev(4, "challenge", "b", "e1", addressed_to=["a"]),
    ]
    moves = {
        "repeat challenge": (ev(5, "challenge", "c", "e1", addressed_to=["a"]), False),
        "counter-challenge": (ev(5, "challenge", "a", "e4", addressed_to=["b"]), False),
        "restated stance": (stance(5, "a", 3), False),
        "changed stance": (stance(5, "a", 2), True),
        "new target": (ev(5, "challenge", "c", "e2", addressed_to=["a"]), True),
        "concession": (ev(5, "concession", "a", "e4"), True),
    }
    for name, (new, progress) in moves.items():
        proto, params, state = _run(base)
        state = _execute(state, proto.next(state, params), [new])
        result = proto.next(state, params)
        assert (getattr(result, "reason", None) != "stalemate") == progress, name


def test_argued_crux_leaves_the_agenda_until_a_stance_moves() -> None:
    events = [stance(1, "a", 1), stance(2, "b", 5), ev(3, "claim", "b", text="z")]
    proto, params, state = _run(events, require_basis_for_change=False)
    step = proto.next(state, params)
    assert _speakers(step) == ["a", "b"]
    state = _execute(state, step, [ev(4, "challenge", "a", "e3", addressed_to=["b"])])
    step = proto.next(state, params)  # "a" argued c1 and nothing moved; "b" must answer
    assert _speakers(step) == ["b"]
    assert [i.ref for i in step.requests[0].agenda] == ["e4", "e3"]  # type: ignore[union-attr]
    state = _execute(state, step, [stance(5, "b", 4)])
    step = proto.next(state, params)  # b moved, so c1 is back for both extremes
    assert _speakers(step) == ["a", "b"]
    assert all("c1" in [i.ref for i in r.agenda] for r in step.requests)  # type: ignore[union-attr]

    proto, params, state = _run([*events[:2], ev(3, "claim", "a", text="w")])
    state = _execute(state, proto.next(state, params), [ev(4, "retract", "a", "e3")])
    assert proto.next(state, params) == Stop(
        reason="stalemate", detail="every crux argued without a stance change"
    )


def test_max_steps_and_failed_steps_hand_over_to_later_phases() -> None:
    proto, params, state = _run([stance(1, "a", 1), stance(2, "b", 5)], max_steps=1)
    state = _execute(state, proto.next(state, params), [stance(3, "a", 2)])
    assert proto.next(state, params) == Stop(reason="completed", detail="max_steps")

    proto, params, state = _run([stance(1, "a", 1), stance(2, "b", 5)])
    state = _execute(state, proto.next(state, params), [], status="failed")
    assert proto.next(state, params) == Stop(reason="stalemate", detail="no accepted turns")


def test_speaker_order_is_identical_for_the_same_seed() -> None:
    # Every participant has one open question, so the cap is decided by the seeded tie-break.
    events = [ev(i + 1, "question", "x", addressed_to=[p]) for i, p in enumerate("abcdef")]
    picks: set[tuple[str, ...]] = set()
    for seed in range(8):
        runs = [_run(events, "abcdef", seed, max_speakers=3) for _ in range(3)]
        orders = [_speakers(proto.next(state, params)) for proto, params, state in runs]
        assert orders == [orders[0]] * 3 and len(orders[0]) == 3 and orders[0] == sorted(orders[0])
        picks.add(tuple(orders[0]))
    assert len(picks) > 1, "the seed never changed the tie-break"

    # The longest agendas win before any tie-break.
    events.append(ev(7, "question", "x", addressed_to=["f"]))
    proto, params, state = _run(events, "abcdef", 0, max_speakers=1)
    assert _speakers(proto.next(state, params)) == ["f"]


def test_sequence_reaches_synthesis_after_the_debate() -> None:
    spec = {
        "name": "sequence",
        "params": {"phases": [{"name": "moderated_debate"}, {"name": "synthesize"}]},
    }
    proto, params, state = _run([stance(1, "a", 1), stance(2, "b", 5)])
    run_spec = RunSpec.model_validate({**state.spec.model_dump(), "protocol": spec})
    state = state.model_copy(update={"spec": run_spec})
    proto, params = default_registry().build(run_spec.protocol)
    step = proto.next(state, params)
    assert isinstance(step, Step) and step.protocol_path == "sequence/0:moderated_debate"
    state = _execute(state, step, [])
    synth = proto.next(state, params)
    assert _speakers(synth) == ["s"]


def test_only_respond_capable_participants_speak() -> None:
    events = [ev(1, "question", "a", addressed_to=["s"])]
    proto, params, state = _run(events)
    assert proto.next(state, params) == Stop(
        reason="stalemate", detail="no respond-capable participant has an agenda"
    )
