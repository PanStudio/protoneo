"""Anonymized stance distributions per criterion (used by ``delphi``, architecture §7.2).

A ``Distribution`` summarizes the current valid stances on one criterion with
no speaker identities: the sorted values, and on ordered scales the median
and the interquartile range of the normalized positions. ``render_distribution``
turns it into prompt text that lists the others' reasons ordered by value and
then by text, so the order reveals nothing about who spoke.

Quartiles use linear interpolation between order statistics (the common
``numpy.percentile`` default), so one stance gives an IQR of 0.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from protoneo.core.scale import ScaleValue
from protoneo.core.spec import Criterion
from protoneo.ledger.state import LedgerState

__all__ = ["Distribution", "distribution", "quantile", "render_distribution"]

SYSTEM = "system"


class Reason(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    speaker: str
    value: ScaleValue
    text: str


class Distribution(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    criterion_id: str
    values: list[ScaleValue]
    """Current on-scale stance values, in scale order when ordered."""
    median: float | None = None
    """Median normalized position. ``None`` on unordered scales or without stances."""
    iqr: float | None = None
    """Interquartile range of normalized positions. ``None`` when ``median`` is."""
    reasons: list[Reason] = []

    @property
    def n(self) -> int:
        return len(self.values)


def quantile(sorted_values: Sequence[float], q: float) -> float:
    """The ``q`` quantile of ``sorted_values`` by linear interpolation."""
    if not sorted_values:
        raise ValueError("quantile of no values")
    pos = q * (len(sorted_values) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def distribution(state: LedgerState, criterion: Criterion) -> Distribution:
    """The distribution of current valid stances on ``criterion``, ``system`` excluded."""
    scale = criterion.scale
    stances = [
        ev
        for pid, ev in sorted(state.current_stances(criterion.criterion_id).items())
        if pid != SYSTEM and ev.value is not None and scale.contains(ev.value)
    ]
    reasons = [
        Reason(speaker=ev.speaker, value=ev.value, text=ev.text)
        for ev in stances
        if ev.value is not None
    ]
    if not scale.ordered:
        values = sorted((r.value for r in reasons), key=str)
        return Distribution(criterion_id=criterion.criterion_id, values=values, reasons=reasons)
    reasons.sort(key=lambda r: (scale.normalize(r.value), r.text))
    positions = [scale.normalize(r.value) for r in reasons]
    if not positions:
        return Distribution(criterion_id=criterion.criterion_id, values=[])
    return Distribution(
        criterion_id=criterion.criterion_id,
        values=[r.value for r in reasons],
        median=quantile(positions, 0.5),
        iqr=quantile(positions, 0.75) - quantile(positions, 0.25),
        reasons=reasons,
    )


def _one_line(text: str) -> str:
    return " ".join(text.split())


def render_distribution(
    state: LedgerState, criteria: Sequence[Criterion], *, viewer_id: str
) -> str:
    """Per criterion: the panel's values, median and IQR, and the reasons of everyone else."""
    blocks: list[str] = []
    for c in criteria:
        d = distribution(state, c)
        if not d.values:
            blocks.append(f"Criterion {c.criterion_id}: no current stances.")
            continue
        head = f"Criterion {c.criterion_id}: {d.n} current stances, values "
        head += ", ".join(str(v) for v in d.values)
        if d.median is not None and d.iqr is not None:
            median = c.scale.denormalize(d.median)
            head += f"; median about {median}; interquartile range {d.iqr:.2f} of the scale"
        lines = [head + "."]
        others = [r for r in d.reasons if r.speaker != viewer_id and r.text.strip()]
        lines += [f"- value {r.value}: {_one_line(r.text)}" for r in others]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) if blocks else "(no criteria)"
