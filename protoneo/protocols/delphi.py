"""``delphi``: blind reassessment rounds over an anonymized distribution (§7.2).

Each round, every participant with the ``assess`` capability gets a blind
``vote`` turn. Its instructions carry the panel's current stance distribution
per criterion and the other participants' reasons, with no identities
(``LedgerView.render_distribution``). The turn sees only the participant's own
earlier events, so the distribution is the only channel from the others.

Convergence is measured on ordered criteria by the interquartile range of
normalized stance positions. After each round the protocol compares the IQR
now with the IQR when the round was scheduled. It stops with:

- ``consensus`` when every criterion has at least two stances and an IQR of 0,
  checked before the first round too, so an agreeing panel is not polled again;
- ``completed`` (``iqr converged``) when no ordered criterion's IQR moved by
  ``epsilon`` or more (a criterion first assessed in the round counts as moved);
- ``completed`` (``max_rounds``) after ``max_rounds`` rounds;
- ``stalemate`` when the last round accepted no turns;
- ``quorum_failed`` when nobody can assess.

Unordered criteria are shown in the distribution but have no IQR, so they
never hold a delphi open.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from protoneo.core.spec import Criterion
from protoneo.ledger.distribution import distribution
from protoneo.ledger.state import LedgerState
from protoneo.ledger.views import LedgerView, state_as_of
from protoneo.protocols.base import Protocol, Step, Stop, TurnKind
from protoneo.protocols.state import RunState

__all__ = ["DELPHI_INSTRUCTIONS", "Delphi", "DelphiParams", "iqr_by_criterion"]

DELPHI_INSTRUCTIONS = (
    "Reassess each criterion. Below is the panel's current distribution of stances and the "
    "reasons the other panelists gave, without their identities. Give one stance per "
    "criterion. Keep your value or move it, and say in the stance text which reason or "
    "piece of evidence decided it."
)


class DelphiParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    max_rounds: int = Field(default=3, ge=1)
    epsilon: float = Field(default=0.05, ge=0.0, le=1.0)
    """Smallest IQR change, in normalized scale units, that counts as movement."""


def iqr_by_criterion(ledger: LedgerState, criteria: list[Criterion]) -> dict[str, float]:
    """IQR of normalized current stances for each ordered criterion with stances."""
    out: dict[str, float] = {}
    for c in criteria:
        d = distribution(ledger, c)
        if d.iqr is not None:
            out[c.criterion_id] = d.iqr
    return out


def _agreed(ledger: LedgerState, criteria: list[Criterion]) -> bool:
    if not criteria:
        return False
    for c in criteria:
        d = distribution(ledger, c)
        if d.n < 2 or len({str(v) for v in d.values}) != 1:
            return False
    return True


def _max_change(before: dict[str, float], after: dict[str, float]) -> float:
    """Largest IQR move. A criterion that had no stances before the round counts as 1."""
    return max((abs(v - before[k]) if k in before else 1.0 for k, v in after.items()), default=0.0)


class Delphi(Protocol):
    name = "delphi"
    Params = DelphiParams

    def next(self, state: RunState, params: BaseModel) -> Step | Stop:
        p = self.params_of(params, DelphiParams)
        criteria = list(state.spec.criteria)
        if not criteria:
            return Stop(reason="completed", detail="no criteria to reassess")
        if _agreed(state.ledger, criteria):
            return Stop(reason="consensus", detail="every criterion has one value")
        last = state.latest_step()
        if last is not None:
            if state.accepted_count(last) == 0:
                return Stop(reason="stalemate", detail="no accepted turns")
            before = iqr_by_criterion(state_as_of(state.ledger, last.as_of_seq), criteria)
            change = _max_change(before, iqr_by_criterion(state.ledger, criteria))
            if change < p.epsilon:
                return Stop(
                    reason="completed",
                    detail=f"iqr converged (largest change {change:.3f} < {p.epsilon})",
                )
            if len(state.steps) >= p.max_rounds:
                return Stop(reason="completed", detail="max_rounds")
        return self._round(state, criteria)

    def _round(self, state: RunState, criteria: list[Criterion]) -> Step | Stop:
        voters = [x.participant_id for x in state.spec.participants if "assess" in x.capabilities]
        if not voters:
            return Stop(reason="quorum_failed", detail="no participant has the assess capability")
        agenda = state.criteria_agenda()
        requests = []
        for pid in voters:
            view = LedgerView.build(
                state.ledger, viewer_id=pid, visibility="blind",
                participants=state.spec.participants, seed=state.spec.seed,
            )  # fmt: skip
            requests.append(
                state.request(
                    self.name,
                    pid,
                    TurnKind.VOTE,
                    phase="delphi",
                    round=len(state.steps) + 1,
                    visibility="blind",
                    agenda=agenda,
                    instructions=f"{DELPHI_INSTRUCTIONS}\n\n{view.render_distribution(criteria)}",
                )
            )
        return Step(requests=requests)
