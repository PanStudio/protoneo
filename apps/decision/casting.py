"""Casting a decision panel from a lineup: assessors, one advocate per option, a judge.

Assessors hold ``assess`` and vote; they never advocate. Advocates hold only ``respond``
and a ``tags["advocate"]`` naming their option, which the kernel ``adversarial`` protocol
reads; ``DecisionPolicy`` keeps them from taking stances, so advocacy never counts as a
vote. The judge holds ``adjudicate``. Casting is deterministic for a program, options
and lineup.
"""

from __future__ import annotations

from apps.decision.program import DecisionProgram, Option, Seat
from protoneo.sdk import Capability, Lineup, ParticipantSpec

__all__ = ["ADVOCATE_PREFIX", "cast_panel"]

ADVOCATE_PREFIX = "p_adv_"


def _seat(seat: Seat, lineup: Lineup, caps: set[Capability]) -> ParticipantSpec:
    binding = lineup.resolve(seat.lineup_role)
    return ParticipantSpec(
        participant_id=f"p_{seat.role_id}", kind="ai", role=seat.display_role,
        persona=seat.persona.strip(), model=binding.route, inference=binding.inference,
        capabilities=caps, tags={"role_id": seat.role_id, "lineup_role": seat.lineup_role},
    )  # fmt: skip


def cast_panel(
    program: DecisionProgram, options: list[Option], lineup: Lineup
) -> list[ParticipantSpec]:
    panel = [_seat(s, lineup, {"assess"}) for s in program.assessors]
    roles = program.advocate_lineup_roles
    for i, option in enumerate(options):
        lineup_role = roles[i % len(roles)]
        binding = lineup.resolve(lineup_role)
        panel.append(
            ParticipantSpec(
                participant_id=ADVOCATE_PREFIX + option.option_id.lower().replace("-", "_"),
                kind="ai", role=f"Advocate for option {option.option_id}",
                persona=f"{program.advocate_persona.strip()} Your option: {option.describe()}.",
                model=binding.route, inference=binding.inference, capabilities={"respond"},
                tags={"advocate": option.option_id, "lineup_role": lineup_role},
            )  # fmt: skip
        )
    panel.append(_seat(program.adjudicator, lineup, {"adjudicate"}))
    return panel
