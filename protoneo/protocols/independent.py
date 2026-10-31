"""``independent``: one blind assessment step by every assessing participant (§7.2)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from protoneo.protocols.base import Protocol, Step, Stop, TurnKind
from protoneo.protocols.state import RunState

__all__ = ["Independent", "IndependentParams", "single_step_outcome"]


class IndependentParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    quorum: int | None = Field(default=None, ge=1)
    """Accepted turns needed to complete. ``None`` means every scheduled turn."""
    human_wait: Literal["block", "skip_after"] = "block"
    """Whether the step waits for human assessors, or skips them after the timeout."""
    human_timeout_s: int | None = Field(default=None, ge=1)


def single_step_outcome(state: RunState, quorum: int | None) -> Stop:
    """Outcome of a one-step protocol whose step is terminal (the ``next`` precondition)."""
    step = state.latest_step()
    if step is None:
        raise ValueError("single_step_outcome needs a scheduled step")
    need = len(step.turn_ids) if quorum is None else quorum
    accepted = state.accepted_count(step)
    if accepted < need:
        return Stop(
            reason="quorum_failed",
            detail=f"{accepted} of {len(step.turn_ids)} turns accepted, {need} needed",
        )
    return Stop(reason="completed")


class Independent(Protocol):
    name = "independent"
    Params = IndependentParams

    def next(self, state: RunState, params: BaseModel) -> Step | Stop:
        p = self.params_of(params, IndependentParams)
        if state.steps:
            return single_step_outcome(state, p.quorum)
        assessors = [
            x.participant_id for x in state.spec.participants if "assess" in x.capabilities
        ]
        if not assessors:
            return Stop(reason="quorum_failed", detail="no participant has the assess capability")
        if p.quorum is not None and p.quorum > len(assessors):
            return Stop(
                reason="quorum_failed",
                detail=f"quorum {p.quorum} exceeds {len(assessors)} assessing participants",
            )
        agenda = state.criteria_agenda()
        requests = [
            state.request(
                self.name,
                pid,
                TurnKind.ASSESS,
                phase="independent",
                round=0,
                visibility="blind",
                agenda=agenda,
            )
            for pid in assessors
        ]
        return Step(requests=requests, human_wait=p.human_wait, human_timeout_s=p.human_timeout_s)
