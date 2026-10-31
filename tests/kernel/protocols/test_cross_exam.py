"""``cross_exam`` scheduling and its stop reasons over scripted ledgers (§7.2)."""

from __future__ import annotations

from protoneo.core.turns import TurnKind
from protoneo.protocols.base import Step, Stop
from tests.kernel.protocols.scripted import FIVE, build, ev, execute, person, speakers, stance

PANEL = [person(p, "assess", "respond") for p in "abc"]
LEDGER = [
    ev(1, "claim", "b", text="weak side claim"),
    ev(2, "claim", "b", text="the claim b's stance rests on"),
    stance(3, "a", 1),
    ev(4, "stance", "b", "e2", criterion_id="c1", value=5),
    stance(5, "c", 3),
]


def _agenda(step: Step | Stop) -> list[tuple[str, str]]:
    assert isinstance(step, Step)
    return [(i.kind, i.ref) for s in step.requests for i in s.agenda]


def test_no_criterion_crux_is_consensus() -> None:
    proto, params, state = build("cross_exam", PANEL, [stance(1, "a", 3), stance(2, "b", 3)])
    assert proto.next(state, params) == Stop(reason="consensus")


def test_exchange_examines_the_basis_claim_then_the_target_answers() -> None:
    proto, params, state = build("cross_exam", PANEL, LEDGER)
    step = proto.next(state, params)
    assert speakers(step) == ["a"]
    assert isinstance(step, Step)
    assert (step.requests[0].kind, step.requests[0].round) == (TurnKind.CROSS_EXAMINE, 1)
    assert _agenda(step) == [("criterion", "c1"), ("event", "e2")]

    challenge = ev(6, "challenge", "a", "e2", addressed_to=["b"], text="no baseline")
    state = execute(state, step, [challenge])
    answer_step = proto.next(state, params)
    assert speakers(answer_step) == ["b"]
    assert isinstance(answer_step, Step)
    assert answer_step.requests[0].kind is TurnKind.RESPOND
    assert answer_step.requests[0].require_basis_for_change is True
    assert _agenda(answer_step) == [("event", "e6")]

    # Exchange 2 flips direction: b examines a, who has no claim, so a's stance.
    state = execute(state, answer_step, [ev(7, "answer", "b", "e6", text="see table 2")])
    second = proto.next(state, params)
    assert speakers(second) == ["b"] and _agenda(second) == [("criterion", "c1"), ("event", "e3")]


def test_respond_step_is_skipped_when_nothing_is_open() -> None:
    proto, params, state = build("cross_exam", PANEL, LEDGER)
    state = execute(state, proto.next(state, params), [ev(6, "note", "a", text="no questions")])
    step = proto.next(state, params)
    assert isinstance(step, Step) and step.requests[0].kind is TurnKind.CROSS_EXAMINE
    assert speakers(step) == ["b"] and step.requests[0].round == 2


def test_max_steps_and_stalemates() -> None:
    proto, params, state = build("cross_exam", PANEL, LEDGER, max_steps=1)
    done = execute(state, proto.next(state, params), [])
    assert proto.next(done, params) == Stop(reason="completed", detail="max_steps")

    failed = execute(state, proto.next(state, params), [], status="failed")
    assert proto.next(failed, params) == Stop(reason="stalemate", detail="no accepted turns")

    mute = [person("a", "assess"), person("b", "assess", "respond"), person("c", "respond")]
    proto, params, state = build("cross_exam", mute, LEDGER)
    assert proto.next(state, params) == Stop(
        reason="stalemate", detail="no crux has two respond-capable extremes"
    )


def test_pairs_per_step_takes_the_widest_cruxes_first() -> None:
    criteria = [
        {"criterion_id": "c1", "title": "C1", "scale": FIVE},
        {"criterion_id": "c2", "title": "C2", "scale": FIVE},
    ]
    panel = [person(p, "assess", "respond") for p in "abcd"]
    ledger = [
        stance(1, "a", 2), stance(2, "b", 4),
        stance(3, "c", 1, crit="c2"), stance(4, "d", 5, crit="c2"),
    ]  # fmt: skip
    proto, params, state = build("cross_exam", panel, ledger, criteria=criteria, pairs_per_step=1)
    assert speakers(proto.next(state, params)) == ["c"]
    proto, params, state = build("cross_exam", panel, ledger, criteria=criteria)
    assert speakers(proto.next(state, params)) == ["a", "c"]
