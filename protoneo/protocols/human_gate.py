"""``human_gate``: hold the run until a human has looked at it (§8.5, D-31).

The gate schedules one ``moderate`` turn for the run's human chair and passes once it is
answered or skipped. While it waits the chair can add interventions; those become open
items on the panel's agenda. With ``reask`` the gate asks again whenever a panelist has
spoken since it last asked, which is what lets a ``sequence`` reopen an earlier debate
for the chair's question and then come back to the chair. A run without a human chair
passes through.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from protoneo.core.errors import ValidationFailed
from protoneo.protocols.base import Protocol, Step, Stop, TurnKind
from protoneo.protocols.state import RunState

__all__ = ["GATE_PHASE", "HumanGate", "HumanGateParams", "resolve_chair"]

GATE_PHASE = "gate"


class HumanGateParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    participant_id: str | None = None
    """The human who answers. ``None`` means the run's human with the ``moderate`` capability."""
    label: str = ""
    """What the gate is about, for the human. Stored in the step plan as its rationale."""
    instructions: str = ""
    reask: bool = False
    """Ask again after any panelist has spoken since the gate last asked."""
    human_wait: Literal["block", "skip_after"] = "block"
    human_timeout_s: int | None = Field(default=None, ge=1)


def resolve_chair(state: RunState, participant_id: str | None) -> str | None:
    """The human who holds the gate, or ``None`` when the run has no human chair."""
    if participant_id is not None:
        found = state.spec.participant(participant_id)
        if found.kind != "human":
            raise ValidationFailed(f"gate participant {participant_id!r} is not human")
        return participant_id
    chairs = [
        p.participant_id
        for p in state.spec.participants
        if p.kind == "human" and "moderate" in p.capabilities
    ]
    return chairs[0] if chairs else None


class HumanGate(Protocol):
    name = "human_gate"
    Params = HumanGateParams

    def next(self, state: RunState, params: BaseModel) -> Step | Stop:
        p = self.params_of(params, HumanGateParams)
        chair = resolve_chair(state, p.participant_id)
        if chair is None:
            return Stop(reason="completed", detail="no human chair")
        last = state.latest_step()
        if last is not None and not (p.reask and state.panel_spoke_since(last.as_of_seq)):
            return Stop(reason="completed")
        request = state.request(
            self.name, chair, TurnKind.MODERATE, phase=GATE_PHASE, round=len(state.steps),
            visibility="open", instructions=p.instructions, rationale=p.label,
        )  # fmt: skip
        return Step(requests=[request], human_wait=p.human_wait, human_timeout_s=p.human_timeout_s)
