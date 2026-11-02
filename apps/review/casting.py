"""Casting from a lineup (D-24): one participant per program role, models from the lineup.

Each ``RoleTemplate`` names a lineup role such as ``panel.technical``. The
lineup resolves it to a gateway route and the request settings for that
model, including the thinking controls (D-23). Casting is deterministic: the
same program and lineup always give the same participants in panel order.
Expertise slots and model diversity arrive with S3.04.
"""

from __future__ import annotations

from apps.review.analysis.models import GRAPH_TOOL
from apps.review.policy import load_prompt
from apps.review.programs import Program, RoleTemplate
from protoneo.sdk import Lineup, ParticipantSpec

__all__ = ["cast_from_lineup", "participant_id_for"]


def participant_id_for(role_id: str) -> str:
    return f"p_{role_id}"


def _seat_tools(role: RoleTemplate) -> list[str]:
    """Panel seats reach the paper analysis through the tool only (D-33)."""
    extra = [GRAPH_TOOL] if role.capabilities & {"assess", "respond"} else []
    return list(dict.fromkeys([*role.tools, *extra]))


def cast_from_lineup(program: Program, lineup: Lineup) -> list[ParticipantSpec]:
    """The program's panel as AI participants on the lineup's models."""
    participants: list[ParticipantSpec] = []
    for role in program.panel:
        binding = lineup.resolve(role.lineup_role)
        participants.append(
            ParticipantSpec(
                participant_id=participant_id_for(role.role_id),
                kind="ai",
                role=role.display_role,
                persona=load_prompt(role.persona_file),
                model=binding.route,
                inference=binding.inference,
                tools=_seat_tools(role),
                capabilities=set(role.capabilities),
                tags={"role_id": role.role_id, "lineup_role": role.lineup_role},
            )
        )
    return participants
