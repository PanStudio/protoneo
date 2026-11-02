"""The chair in the schedule (D-31): gates hold, a chair's item outranks a stop, and a
sequence comes back through the debate and the synthesis after the chair has spoken."""

from __future__ import annotations

from typing import Any

from protoneo.ledger.reducer import reduce
from protoneo.ledger.views import LedgerView
from protoneo.protocols.base import Step, Stop
from tests.kernel.protocols.scripted import build, ev, execute, person, stance


def _chair() -> dict[str, Any]:
    return person("h", "moderate")


def _panel() -> list[dict[str, Any]]:
    return [person("a", "assess", "respond"), person("b", "assess", "respond")]


def test_gate_asks_once_and_passes_after_the_answer() -> None:
    proto, params, state = build("human_gate", [*_panel(), _chair()], [])
    step = proto.next(state, params)
    assert isinstance(step, Step)
    assert [(r.participant_id, r.phase) for r in step.requests] == [("h", "gate")]
    assert step.human_wait == "block"
    answered = execute(state, step, [])
    assert isinstance(proto.next(answered, params), Stop)


def test_gate_without_a_chair_passes_through() -> None:
    proto, params, state = build("human_gate", _panel(), [])
    result = proto.next(state, params)
    assert isinstance(result, Stop) and result.reason == "completed"


def test_reask_needs_a_panelist_speaking_after_the_gate() -> None:
    proto, params, state = build("human_gate", [*_panel(), _chair()], [], reask=True)
    answered = execute(state, proto.next(state, params), [ev(1, "note", "h")])
    # The chair's own note and an interview answer do not bring the gate back.
    assert isinstance(proto.next(answered, params), Stop)
    probed = execute(state, proto.next(state, params), [
        ev(1, "answer", "a", ext={"probe": {"asker": "probe:user", "as_of_seq": 0}}),
    ])  # fmt: skip
    assert isinstance(proto.next(probed, params), Stop)
    spoke = execute(state, proto.next(state, params), [ev(1, "answer", "a")])
    assert isinstance(proto.next(spoke, params), Step)


def _stalled(**params: Any) -> tuple[Any, Any, Any]:
    """A debate one quiet step in: the next call would stop for lack of progress."""
    events = [stance(1, "a", 1), stance(2, "b", 5)]
    proto, parsed, state = build("moderated_debate", [*_panel(), _chair()], events, **params)
    return proto, parsed, execute(state, proto.next(state, parsed), [ev(3, "note", "a")])


def _append(state: Any, event: Any) -> Any:
    """An event that arrived between steps, as an intervention does."""
    return state.model_copy(update={"ledger": reduce([*state.ledger.events, event])})


def test_a_chair_item_outranks_a_stalled_debate_and_calls_only_its_addressee() -> None:
    proto, params, state = _stalled()
    assert isinstance(proto.next(state, params), Stop)
    asked = _append(state, ev(4, "question", "h", addressed_to=["b"]))
    step = proto.next(asked, params)
    assert isinstance(step, Step)
    assert [r.participant_id for r in step.requests] == ["b"]
    assert [i.ref for i in step.requests[0].agenda] == ["e4"]
    assert "Chair" in step.requests[0].instructions


def test_a_chair_item_outranks_max_steps_up_to_its_bound() -> None:
    proto, params, state = _stalled(max_steps=1, max_chair_steps=1)
    asked = _append(state, ev(4, "question", "h", addressed_to=["b"]))
    step = proto.next(asked, params)
    assert isinstance(step, Step)
    # The panelist ignores it, so it stays open, and the bound ends the debate anyway.
    second = execute(asked, step, [ev(5, "note", "b")])
    result = proto.next(second, params)
    assert isinstance(result, Stop) and result.detail == "max_steps"


def test_an_answered_chair_item_lets_the_debate_stop() -> None:
    proto, params, state = _stalled()
    asked = _append(state, ev(4, "question", "h", addressed_to=["b"]))
    answered = execute(asked, proto.next(asked, params), [ev(5, "answer", "b", "e4")])
    assert isinstance(proto.next(answered, params), Stop)


def test_a_step_that_accepted_nothing_is_not_retried_for_the_same_item() -> None:
    proto, params, state = _stalled()
    asked = _append(state, ev(4, "question", "h", addressed_to=["b"]))
    failed = execute(asked, proto.next(asked, params), [], status="failed")
    assert isinstance(proto.next(failed, params), Stop)
    again = _append(failed, ev(5, "question", "h", addressed_to=["b"]))
    assert isinstance(proto.next(again, params), Step)


def test_a_question_to_the_chair_does_not_block_consensus() -> None:
    events = [stance(1, "a", 3), stance(2, "b", 3), ev(3, "question", "a", addressed_to=["h"])]
    proto, params, state = build("moderated_debate", [*_panel(), _chair()], events)
    result = proto.next(state, params)
    assert isinstance(result, Stop) and result.reason == "consensus"


def test_synthesis_runs_again_only_after_the_panel_spoke() -> None:
    people = [*_panel(), _chair(), person("s", "synthesize")]
    proto, params, state = build("synthesize", people, [])
    done = execute(state, proto.next(state, params), [ev(1, "note", "s")])
    assert isinstance(proto.next(done, params), Stop)
    chair_note = _append(done, ev(2, "note", "h"))
    assert isinstance(proto.next(chair_note, params), Stop)
    spoke = _append(done, ev(2, "answer", "a"))
    assert isinstance(proto.next(spoke, params), Step)


def test_a_sequence_reopens_the_debate_for_the_chair_and_returns_to_the_gate() -> None:
    phases = [
        {"name": "moderated_debate", "params": {"max_steps": 1}},
        {"name": "human_gate", "params": {"reask": True}},
        {"name": "synthesize"},
    ]
    people = [*_panel(), _chair(), person("s", "synthesize")]
    events = [stance(1, "a", 1), stance(2, "b", 5)]
    proto, params, state = build("sequence", people, events, phases=phases)
    state = execute(state, proto.next(state, params), [ev(3, "note", "a"), ev(4, "note", "b")])
    gate = proto.next(state, params)
    assert isinstance(gate, Step) and gate.requests[0].phase == "gate"

    # The chair asks while the gate waits, then continues.
    state = execute(state, gate, [ev(5, "question", "h", addressed_to=["a"])])
    reopened = proto.next(state, params)
    assert isinstance(reopened, Step) and reopened.requests[0].phase == "debate"
    assert [r.participant_id for r in reopened.requests] == ["a"]

    # The panel answered, so the gate asks again before the synthesis may start.
    state = execute(state, reopened, [ev(6, "answer", "a", "e5")])
    again = proto.next(state, params)
    assert isinstance(again, Step) and again.requests[0].phase == "gate"
    state = execute(state, again, [])
    synth = proto.next(state, params)
    assert isinstance(synth, Step) and synth.requests[0].phase == "synthesize"
    state = execute(state, synth, [ev(7, "note", "s")])
    assert isinstance(proto.next(state, params), Stop)


def test_chair_label_leaves_the_panel_labels_alone() -> None:
    _, _, plain = build("independent", _panel(), [ev(1, "note", "a")])
    _, _, chaired = build("independent", [*_panel(), _chair()], [ev(1, "note", "a")])

    def view(state: Any, viewer: str) -> LedgerView:
        return LedgerView.build(
            state.ledger, viewer_id=viewer, visibility="anonymized",
            participants=state.spec.participants, seed=0,
        )  # fmt: skip

    assert view(plain, "b").label_for("a") == view(chaired, "b").label_for("a")
    assert view(chaired, "a").label_for("h") == "Chair"
    assert view(chaired, "a").resolve_participant("Chair") == "h"
