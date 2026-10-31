"""Turn requests: what a protocol asks one participant to do (architecture §7.1).

These types live in ``core`` rather than ``protocols`` because ``policy`` and
the draft validator sit below ``protocols`` in the layer order (§3) and read
``TurnRequest``. ``protoneo.protocols.base`` re-exports them.

Two fields extend §7.1's ``TurnRequest``: ``protocol_path`` names the protocol
that scheduled the request (the runtime copies it into the step row), and
``require_basis_for_change`` tells the draft validator to apply the stance
basis rule (§8.6, I-9) to the turn. A third, ``rationale``, records why the
protocol scheduled the request as it did (for example a rejected moderator
agenda). It is stored in the step plan for audit and never rendered into a
prompt.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from protoneo.core.canonical import sha256_hex

__all__ = ["AgendaItem", "TurnKind", "TurnRequest", "Visibility", "make_turn_id"]

Visibility = Literal["blind", "anonymized", "open"]


class TurnKind(StrEnum):
    ASSESS = "assess"
    RESPOND = "respond"
    CROSS_EXAMINE = "cross_examine"
    SYNTHESIZE = "synthesize"
    ADJUDICATE = "adjudicate"
    VOTE = "vote"
    MODERATE = "moderate"
    INTERVIEW = "interview"
    WRITE = "write"
    CLERK = "clerk"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def make_turn_id(run_id: str, step_index: int, participant_id: str, kind: TurnKind | str) -> str:
    """Deterministic turn ID from ``(run_id, step_index, participant_id, kind)`` (I-6)."""
    kind_value = kind.value if isinstance(kind, TurnKind) else kind
    return "t_" + sha256_hex(f"{run_id}:{step_index}:{participant_id}:{kind_value}")[:16]


class AgendaItem(_Model):
    kind: Literal["criterion", "event", "free"]
    ref: str
    """A criterion ID or an event ID; free text for ``free`` items."""
    note: str = ""


class TurnRequest(_Model):
    turn_id: str
    participant_id: str
    kind: TurnKind
    phase: str
    round: int = Field(ge=0)
    agenda: list[AgendaItem] = []
    visibility: Visibility
    as_of_seq: int = Field(ge=0)
    instructions: str = ""
    protocol_path: str = Field(min_length=1)
    require_basis_for_change: bool = False
    rationale: str = ""
