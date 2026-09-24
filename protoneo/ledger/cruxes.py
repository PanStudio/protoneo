"""Crux detection: what the panel still disputes (architecture §6.3).

A **criterion crux** is a criterion whose current stances disagree. On
numeric and ordinal scales the spread is ``max - min`` of the normalized
values, and the criterion is a crux when the spread reaches the threshold
(inclusive). On categorical and boolean scales any disagreement is a crux,
and the spread is the share of stances outside the most common value. Text
scales never produce criterion cruxes, and neither do criteria with fewer
than two current stances.

A **claim crux** is a valid claim with at least one open challenge or
correction targeting it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from protoneo.core.scale import ScaleValue
from protoneo.core.spec import Criterion
from protoneo.ledger.state import LedgerState

__all__ = ["DEFAULT_CRUX_THRESHOLD", "Crux", "claim_cruxes", "criterion_crux", "find_cruxes"]

DEFAULT_CRUX_THRESHOLD = 0.25
_EPS = 1e-9


class Crux(BaseModel):
    """One disputed criterion or claim.

    ``values`` maps participant IDs to current stance values (criterion cruxes).
    ``extremes`` holds two participants who disagree most: the lowest and
    highest holders on ordered scales, or a holder of the most common value and
    a holder of the runner-up on unordered ones. Ties go to the smaller
    participant ID. ``open_items`` lists the open challenges and corrections
    against a claim crux, oldest first.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["criterion", "claim"]
    criterion_id: str | None = None
    event_id: str | None = None
    spread: float = 0.0
    values: dict[str, ScaleValue] = {}
    extremes: list[str] = []
    open_items: list[str] = []


def find_cruxes(
    state: LedgerState,
    criteria: Sequence[Criterion],
    threshold: float = DEFAULT_CRUX_THRESHOLD,
) -> list[Crux]:
    """Criterion cruxes in criteria order, then claim cruxes in claim order."""
    found = [criterion_crux(state, c, threshold) for c in criteria]
    return [c for c in found if c is not None] + claim_cruxes(state)


def criterion_crux(
    state: LedgerState, criterion: Criterion, threshold: float = DEFAULT_CRUX_THRESHOLD
) -> Crux | None:
    scale = criterion.scale
    if scale.kind == "text":
        return None
    values = {
        pid: ev.value
        for pid, ev in state.current_stances(criterion.criterion_id).items()
        if ev.value is not None and scale.contains(ev.value)
    }
    if len(values) < 2:
        return None
    if scale.kind in ("numeric", "ordinal"):
        positions = {pid: scale.normalize(v) for pid, v in values.items()}
        low = min(positions, key=lambda p: (positions[p], p))
        high = min(positions, key=lambda p: (-positions[p], p))
        spread = positions[high] - positions[low]
        if spread < threshold - _EPS:
            return None
        extremes = [low, high]
    else:
        ranked = _ranked_values(values, scale.levels() or [])
        if len(ranked) < 2:
            return None
        spread = 1.0 - Counter(values.values())[ranked[0]] / len(values)
        extremes = [min(p for p, v in values.items() if v == r) for r in ranked[:2]]
    return Crux(
        kind="criterion", criterion_id=criterion.criterion_id, spread=spread,
        values=values, extremes=extremes,
    )  # fmt: skip


def _ranked_values(values: dict[str, ScaleValue], levels: list[ScaleValue]) -> list[ScaleValue]:
    """Distinct values, most held first, ties in scale order."""
    counts = Counter(values.values())
    return sorted(counts, key=lambda v: (-counts[v], levels.index(v) if v in levels else 0))


def claim_cruxes(state: LedgerState) -> list[Crux]:
    """Valid claims with at least one open challenge or correction."""
    against: dict[str, list[str]] = {}
    for ev in state.events:
        if ev.kind not in ("challenge", "correction") or not state.is_open(ev.event_id):
            continue
        for target in ev.targets:
            if target in state and state.event(target).kind == "claim":
                against.setdefault(target, []).append(ev.event_id)
    out: list[Crux] = []
    for claim_id, items in sorted(against.items(), key=lambda kv: state.event(kv[0]).seq):
        if state.is_valid(claim_id):
            out.append(Crux(kind="claim", event_id=claim_id, open_items=items))
    return out
