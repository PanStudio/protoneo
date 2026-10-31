"""``moderated_debate`` with a moderator: agenda from the note, or a recorded fallback."""

from __future__ import annotations

from typing import Any

import pytest

from protoneo.core.errors import ValidationFailed
from protoneo.core.turns import TurnKind
from protoneo.ledger.views import LedgerView
from protoneo.protocols.base import Step, Stop
from protoneo.protocols.state import RunState
from tests.kernel.protocols.scripted import build, ev, execute, person, speakers, stance

PANEL = [*(person(p, "assess", "respond") for p in "abc"), person("m", "moderate")]
SPLIT = [stance(1, "a", 1), stance(2, "b", 5), stance(3, "c", 3)]


def _note(seq: int, agenda: Any) -> Any:
    return ev(seq, "note", "m", text="focus on b", ext={"agenda": agenda})


def _label(state: RunState, pid: str) -> str:
    view = LedgerView.build(
        state.ledger, viewer_id="m", visibility="open",
        participants=state.spec.participants, seed=state.spec.seed,
    )  # fmt: skip
    return view.label_for(pid)


def test_moderate_step_comes_first_and_lists_labeled_proposals() -> None:
    proto, params, state = build("moderated_debate", PANEL, SPLIT, moderator="m")
    step = proto.next(state, params)
    assert speakers(step) == ["m"] and isinstance(step, Step)
    req = step.requests[0]
    assert (req.kind, req.phase, req.visibility) == (TurnKind.MODERATE, "moderate", "open")
    [item] = req.agenda
    assert (item.kind, item.ref) == ("criterion", "c1")
    assert item.note == f"proposed for {_label(state, 'a')}, {_label(state, 'b')}"


def test_valid_moderator_agenda_sets_the_respond_step() -> None:
    proto, params, state = build("moderated_debate", PANEL, SPLIT, moderator="m")
    agenda = [{"participant": _label(state, "b"), "kind": "criterion", "ref": "c1", "note": "x"}]
    state = execute(state, proto.next(state, params), [_note(4, agenda)])
    step = proto.next(state, params)
    assert speakers(step) == ["b"] and isinstance(step, Step)
    req = step.requests[0]
    assert (req.kind, req.round, req.rationale) == (
        TurnKind.RESPOND, 1, "agenda from moderator note e4",
    )  # fmt: skip
    assert [(i.kind, i.ref, i.note) for i in req.agenda] == [("criterion", "c1", "x")]


@pytest.mark.parametrize(
    ("agenda", "why"),
    [
        ([{"participant": "b", "kind": "event", "ref": "e99", "note": ""}],
         "moderator agenda in e4 rejected: event 'e99' does not exist"),
        ([{"participant": "m", "kind": "criterion", "ref": "c1", "note": ""}],
         "moderator agenda in e4 rejected: participant 'm' is not a respond-capable panelist"),
        ([], "moderator agenda in e4 is empty or not a list"),
    ],
)  # fmt: skip
def test_invalid_agenda_falls_back_and_the_plan_records_it(agenda: Any, why: str) -> None:
    proto, params, state = build("moderated_debate", PANEL, SPLIT, moderator="m")
    state = execute(state, proto.next(state, params), [_note(4, agenda)])
    step = proto.next(state, params)
    assert speakers(step) == ["a", "b"] and isinstance(step, Step)
    for req in step.requests:
        assert req.rationale == f"{why}; fell back to the rule-based agenda"
        assert [(i.kind, i.ref) for i in req.agenda] == [("criterion", "c1")]


def test_failed_moderate_turn_falls_back() -> None:
    proto, params, state = build("moderated_debate", PANEL, SPLIT, moderator="m")
    state = execute(state, proto.next(state, params), [], status="failed")
    step = proto.next(state, params)
    assert speakers(step) == ["a", "b"] and isinstance(step, Step)
    assert step.requests[0].rationale.startswith("no moderator note with ext.agenda")


def test_rounds_alternate_and_only_respond_steps_count() -> None:
    proto, params, state = build("moderated_debate", PANEL, SPLIT, moderator="m", max_steps=2)
    state = execute(state, proto.next(state, params), [])
    state = execute(state, proto.next(state, params), [stance(4, "a", 2)])
    again = proto.next(state, params)
    assert speakers(again) == ["m"] and again.requests[0].round == 2  # type: ignore[union-attr]
    state = execute(state, again, [])
    state = execute(state, proto.next(state, params), [stance(5, "a", 3)])
    assert proto.next(state, params) == Stop(reason="completed", detail="max_steps")


def test_moderator_needs_the_moderate_capability() -> None:
    proto, params, state = build("moderated_debate", PANEL, SPLIT, moderator="a")
    with pytest.raises(ValidationFailed, match="moderate capability"):
        proto.next(state, params)
