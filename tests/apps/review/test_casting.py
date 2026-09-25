"""Casting from a lineup: one participant per program role, models and thinking from the lineup."""

from __future__ import annotations

from pathlib import Path

from apps.review.casting import cast_from_lineup
from apps.review.programs import load_program
from protoneo.llm.lineup import Lineup


def test_cast_from_lineup_follows_roles(lineup_home: Path) -> None:
    lineup = Lineup.load("synthetic", home=lineup_home)
    program = load_program("adaptive_venue")
    cast = cast_from_lineup(program, lineup)

    assert [p.participant_id for p in cast] == [f"p_{r.role_id}" for r in program.panel]
    models = {p.participant_id: p.model for p in cast}
    assert models == {
        "p_technical": "dyn/fast-model",
        "p_novelty": "edge/mid-model",
        "p_clarity": "zb/light-model",
        "p_skeptic": "dyn/fast-model",
        "p_synthesizer": "dyn/big-model",
    }
    panel = cast[0].inference
    assert panel.reasoning_effort == "none"
    assert panel.extra_body["chat_template_kwargs"] == {"enable_thinking": False}
    synth = cast[-1].inference
    assert (synth.reasoning_effort, synth.max_tokens) == ("medium", 16384)
    assert synth.extra_body["chat_template_kwargs"] == {"enable_thinking": True}
    assert cast[-1].capabilities == {"synthesize"}
    assert all(p.persona for p in cast)
    assert cast == cast_from_lineup(program, lineup)
