"""``independent``: one blind assessment step by every assessing participant (§7.2).

A model seat whose turn fails (every attempt rejected, or an error) gets a fresh
turn in a retry step, up to ``retries`` times, while the quorum is still short.
The retry is blind like the first step, so it cannot read the other seats'
accepted assessments. Completion counts each participant once across the steps.
"""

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
    retries: int = Field(default=1, ge=0)
    """Retry steps for model seats whose turn failed, before the quorum is judged."""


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
            retry = self._retry(state, p)
            return retry if retry is not None else _seat_outcome(state, p.quorum)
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
        return self._step(state, p, assessors)

    def _step(self, state: RunState, p: IndependentParams, pids: list[str]) -> Step:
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
            for pid in pids
        ]
        return Step(requests=requests, human_wait=p.human_wait, human_timeout_s=p.human_timeout_s)

    def _retry(self, state: RunState, p: IndependentParams) -> Step | None:
        """A step for the model seats whose latest turn failed, if retries remain."""
        if len(state.steps) > p.retries:
            return None
        seats, accepted = _seats(state)
        if len(accepted) >= (len(seats) if p.quorum is None else p.quorum):
            return None
        models = {x.participant_id for x in state.spec.participants if x.kind != "human"}
        latest = {t.participant_id: t.status for s in state.steps for t in state.step_turns(s)}
        failed = [pid for pid in seats if pid in models and latest.get(pid) == "failed"]
        return self._step(state, p, failed) if failed else None


def _seats(state: RunState) -> tuple[list[str], set[str]]:
    """The participants the first step scheduled, and those with an accepted turn in any step."""
    seats = [t.participant_id for t in state.step_turns(state.steps[0])]
    accepted = {
        t.participant_id
        for s in state.steps
        for t in state.step_turns(s)
        if t.status == "accepted"
    }
    return seats, accepted


def _seat_outcome(state: RunState, quorum: int | None) -> Stop:
    seats, accepted = _seats(state)
    need = len(seats) if quorum is None else quorum
    if len(accepted) < need:
        return Stop(
            reason="quorum_failed",
            detail=f"{len(accepted)} of {len(seats)} turns accepted, {need} needed",
        )
    return Stop(reason="completed")
