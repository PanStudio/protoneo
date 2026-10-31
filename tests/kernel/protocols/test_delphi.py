"""``delphi`` scheduling and its stop reasons over scripted ledgers (§7.2)."""

from __future__ import annotations

from protoneo.core.turns import TurnKind
from protoneo.protocols.base import Step, Stop
from tests.kernel.protocols.scripted import build, execute, person, speakers, stance

PANEL = [person(p, "assess") for p in ("p_low", "p_high", "p_mid")]
SPLIT = [
    stance(1, "p_low", 1, text="the baseline is missing"),
    stance(2, "p_high", 5, text="the speedup is measured end to end"),
    stance(3, "p_mid", 3, text="mixed evidence"),
]


def test_agreeing_panel_is_consensus_without_a_round() -> None:
    proto, params, state = build("delphi", PANEL, [stance(i, p, 3) for i, p in enumerate(
        ("p_low", "p_high", "p_mid"), start=1)])  # fmt: skip
    assert proto.next(state, params) == Stop(
        reason="consensus", detail="every criterion has one value"
    )


def test_round_is_blind_and_shows_the_anonymized_distribution() -> None:
    proto, params, state = build("delphi", PANEL, SPLIT)
    step = proto.next(state, params)
    assert speakers(step) == ["p_low", "p_high", "p_mid"]
    assert isinstance(step, Step)
    for req in step.requests:
        assert (req.kind, req.phase, req.round, req.visibility) == (
            TurnKind.VOTE, "delphi", 1, "blind",
        )  # fmt: skip
        assert "values 1, 3, 5" in req.instructions
        assert "interquartile range 0.50" in req.instructions
        assert not any(pid in req.instructions for pid in ("p_low", "p_high", "p_mid"))
    low = step.requests[0].instructions
    assert "value 5: the speedup is measured end to end" in low
    assert "value 3: mixed evidence" in low
    assert "the baseline is missing" not in low  # a viewer is not shown their own reason


def test_stops_when_the_iqr_stops_moving() -> None:
    proto, params, state = build("delphi", PANEL, SPLIT)
    # Round 1: p_low moves 1 -> 2, IQR 0.50 -> 0.375, a change of 0.125 >= epsilon.
    state = execute(state, proto.next(state, params), [stance(4, "p_low", 2)])
    step = proto.next(state, params)
    assert isinstance(step, Step) and step.requests[0].round == 2
    # Round 2: nobody moves.
    state = execute(state, step, [stance(5, "p_low", 2), stance(6, "p_high", 5)])
    assert proto.next(state, params) == Stop(
        reason="completed", detail="iqr converged (largest change 0.000 < 0.05)"
    )


def test_max_rounds_stalemate_and_quorum() -> None:
    proto, params, state = build("delphi", PANEL, SPLIT, max_rounds=1)
    moved = execute(state, proto.next(state, params), [stance(4, "p_low", 2)])
    assert proto.next(moved, params) == Stop(reason="completed", detail="max_rounds")

    failed = execute(state, proto.next(state, params), [], status="failed")
    assert proto.next(failed, params) == Stop(reason="stalemate", detail="no accepted turns")

    proto, params, state = build("delphi", [person("x", "respond")], SPLIT)
    assert proto.next(state, params) == Stop(
        reason="quorum_failed", detail="no participant has the assess capability"
    )


def test_first_assessment_inside_delphi_counts_as_movement() -> None:
    proto, params, state = build("delphi", PANEL, [])
    state = execute(
        state, proto.next(state, params), [stance(1, "p_low", 3), stance(2, "p_high", 4)]
    )
    step = proto.next(state, params)
    assert isinstance(step, Step) and step.requests[0].round == 2
