"""The default prompt holds every required part and leaks no IDs or models.

This replaces the snapshot check in the S1.12 card, because rule 20 bans
snapshot tests.
"""

from __future__ import annotations

from collections.abc import Callable

from protoneo.core.canonical import canonical_json
from protoneo.core.turns import TurnRequest
from protoneo.ledger.views import LedgerView
from protoneo.participants import TurnContext
from protoneo.participants.render import default_render
from protoneo.policy import GenericPolicy

SECTIONS = ["SOURCE", "CRITERIA", "TASK", "LEDGER", "AGENDA", "ITEMS ADDRESSED TO YOU", "OUTPUT"]


def test_default_prompt_has_every_part_and_no_ids(
    make_ctx: Callable[..., TurnContext], turn_request: TurnRequest
) -> None:
    ctx = make_ctx()
    policy = GenericPolicy()
    view = LedgerView.build(
        ctx.ledger, viewer_id="p_a", visibility="anonymized", participants=ctx.spec.participants,
        seed=ctx.spec.seed, as_of_seq=turn_request.as_of_seq,
    )  # fmt: skip
    contract = policy.contract(turn_request, ctx.participant, ctx.spec)
    prompt = default_render(
        turn_request, view, ctx.spec, ctx.participant, policy, contract, ctx.spans
    )

    assert ctx.participant.persona not in prompt.system
    role = prompt.user.index("=== YOUR ROLE ===")
    assert prompt.user.index("=== CRITERIA ===") < role < prompt.user.index("=== TASK ===")
    user = prompt.user
    positions = [user.index(f"=== {name} ===") for name in SECTIONS]
    assert positions == sorted(positions) and positions[0] == 0
    for text in ("⟦s:0⟧ # Intro", "⟦s:1⟧ Alpha systems", "⟦s:2⟧ We measure"):
        assert text in user
    assert "q1: Soundness. Is the method sound?" in user
    assert "1 = weak; 2 = fair; 3 = good; 4 = strong" in user
    assert "Assess the source." in user and contract.instructions.strip() in user
    assert canonical_json(contract.schema_) in user and "Return only one JSON object" in user

    b, c = view.label_for("p_b"), view.label_for("p_c")
    assert f"e1 | {b} | claim" in user and f"e2 | {c} | question" in user
    agenda = user.split("=== AGENDA ===")[1].split("===")[0]
    assert "criterion q1: Soundness" in agenda and f"e1 | {b} | claim" in agenda
    items = user.split("=== ITEMS ADDRESSED TO YOU ===")[1].split("===")[0]
    assert "How many nodes were used?" in items

    everything = prompt.system + user
    for leak in ("p_a", "p_b", "p_c", ctx.participant.model or "?"):
        assert leak not in everything
