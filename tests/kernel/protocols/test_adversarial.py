"""``adversarial`` scheduling: alternating advocates, then ruling before decision (§7.2)."""

from __future__ import annotations

import pytest

from protoneo.core.errors import ValidationFailed
from protoneo.core.turns import TurnKind
from protoneo.protocols.base import Step, Stop
from tests.kernel.protocols.scripted import build, ev, execute, person, speakers, stance

PANEL = [
    person("pro", "respond", advocate="adopt"),
    person("con", "respond", advocate="reject"),
    person("judge", "adjudicate"),
]
CHAIR = [
    {
        "criterion_id": "c1", "title": "C",
        "scale": {"kind": "numeric", "min": 1, "max": 5, "step": 1}, "decision_rule": "chair",
    }
]  # fmt: skip


def test_advocates_alternate_then_the_judge_rules_then_decides() -> None:
    proto, params, state = build("adversarial", PANEL, [], criteria=CHAIR, rounds=1)
    step = proto.next(state, params)
    assert speakers(step) == ["pro"] and isinstance(step, Step)
    assert step.requests[0].kind is TurnKind.RESPOND and "'adopt'" in step.requests[0].instructions
    state = execute(state, step, [ev(1, "claim", "pro", text="cheaper"), stance(2, "pro", 5)])

    step = proto.next(state, params)
    assert speakers(step) == ["con"]
    challenge = ev(3, "challenge", "con", "e1", addressed_to=["pro"], text="hidden cost")
    state = execute(state, step, [challenge, stance(4, "con", 1)])

    rule = proto.next(state, params)
    assert speakers(rule) == ["judge"] and isinstance(rule, Step)
    req = rule.requests[0]
    assert (req.kind, req.phase, req.visibility) == (TurnKind.ADJUDICATE, "rule", "open")
    assert [(i.kind, i.ref) for i in req.agenda] == [("criterion", "c1"), ("event", "e1")]
    ruling = ev(5, "ruling", "judge", "e1", text="cost is real", ext={"outcome": "overturned"})
    state = execute(state, rule, [ruling])
    assert not state.ledger.is_valid("e1")

    decide = proto.next(state, params)
    assert isinstance(decide, Step)
    assert (decide.requests[0].phase, decide.requests[0].as_of_seq) == ("decide", 5)
    assert [(i.kind, i.ref) for i in decide.requests[0].agenda] == [("criterion", "c1")]
    state = execute(state, decide, [ev(6, "decision", "judge", "e5", criterion_id="c1", value=2)])
    assert proto.next(state, params) == Stop(reason="completed")
    phases = [state.turns[s.turn_ids[0]].phase for s in state.steps]
    assert phases == ["argue", "argue", "rule", "decide"]


def test_rounds_repeat_the_alternation_and_no_dispute_skips_the_ruling() -> None:
    proto, params, state = build("adversarial", PANEL, [], rounds=2)
    order = []
    for _ in range(4):
        step = proto.next(state, params)
        order += [(r.participant_id, r.round) for r in step.requests]  # type: ignore[union-attr]
        state = execute(state, step, [])
    assert order == [("pro", 1), ("con", 1), ("pro", 2), ("con", 2)]
    decide = proto.next(state, params)
    assert isinstance(decide, Step) and decide.requests[0].phase == "decide"


def test_failed_adjudication_is_quorum_failed() -> None:
    proto, params, state = build("adversarial", PANEL, [], rounds=1)
    for _ in range(2):
        state = execute(state, proto.next(state, params), [])
    state = execute(state, proto.next(state, params), [], status="failed")
    assert proto.next(state, params) == Stop(
        reason="quorum_failed", detail="decide turn not accepted"
    )


def test_needs_an_adjudicator_and_two_positions() -> None:
    proto, params, state = build("adversarial", PANEL[:2], [])
    with pytest.raises(ValidationFailed, match="adjudicate"):
        proto.next(state, params)
    one_side = [person("pro", "respond", advocate="adopt"), PANEL[2]]
    proto, params, state = build("adversarial", one_side, [])
    with pytest.raises(ValidationFailed, match="two distinct positions"):
        proto.next(state, params)
