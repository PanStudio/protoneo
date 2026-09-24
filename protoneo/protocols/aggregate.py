"""Kernel decisions: one ``system`` decision draft per criterion (architecture §7.3).

Rules, applied to the current valid stances of every participant except
``system``:

- ``median``: the lower median, so ties go to the lower value. Ordinal label
  scales are ordered by level.
- ``mean``: the confidence-weighted mean of normalized positions, mapped back
  onto the scale grid with ``Scale.denormalize``. A missing confidence weighs 1.
- ``majority``: the most frequent value. A tie leaves ``value=None`` and lists
  the tied values in ``ext.tie``.
- ``chair``: the chair's own decision event on the criterion, which must be
  on-scale. Without one the kernel falls back to the median (``ext.fallback``);
  on an unordered scale there is no median and the value stays ``None``.
- ``none``: no value.

Every draft records ``ext.method`` and ``ext.distribution`` (participant to
value). A criterion with no usable stance gets ``ext.unassessed = True``.
Stances whose value is missing or off-scale are left out and listed in
``ext.excluded``, so nothing disappears silently.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from protoneo.core.errors import ValidationFailed
from protoneo.core.spec import Criterion, ParticipantSpec, Scale, ScaleValue
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEvent, LedgerEventDraft

__all__ = ["aggregate_decisions", "chair_decisions_from"]

SYSTEM = "system"


def aggregate_decisions(
    ledger: LedgerState,
    criteria: Sequence[Criterion],
    *,
    chair_decisions: Mapping[str, LedgerEvent] | None = None,
) -> list[LedgerEventDraft]:
    """One decision draft per criterion, in order, for the kernel to commit as ``system``."""
    chairs = chair_decisions or {}
    return [_decide(ledger, c, chairs.get(c.criterion_id)) for c in criteria]


def chair_decisions_from(
    ledger: LedgerState, participants: Iterable[ParticipantSpec]
) -> dict[str, LedgerEvent]:
    """Latest valid decision per criterion by a participant able to synthesize or adjudicate."""
    chairs = {
        p.participant_id for p in participants if p.capabilities & {"synthesize", "adjudicate"}
    }
    found: dict[str, LedgerEvent] = {}
    for ev in ledger.events:
        if (
            ev.kind == "decision"
            and ev.speaker in chairs
            and ev.criterion_id is not None
            and ledger.is_valid(ev.event_id)
        ):
            found[ev.criterion_id] = ev
    return found


def _decide(
    ledger: LedgerState, criterion: Criterion, chair: LedgerEvent | None
) -> LedgerEventDraft:
    scale = criterion.scale
    stances: dict[str, LedgerEvent] = {}
    excluded: list[str] = []
    for pid, ev in ledger.current_stances(criterion.criterion_id).items():
        if pid == SYSTEM:
            continue
        if ev.value is None or not scale.contains(ev.value):
            excluded.append(ev.event_id)
        else:
            stances[pid] = ev
    ext: dict[str, Any] = {
        "method": criterion.decision_rule,
        "distribution": {pid: ev.value for pid, ev in stances.items()},
    }
    if excluded:
        ext["excluded"] = excluded
    targets = [ev.event_id for ev in stances.values()]
    if criterion.decision_rule == "chair" and chair is not None:
        return _chair(criterion, chair, ext)
    if not stances:
        ext["unassessed"] = True
        return _draft(criterion, None, [], ext, "no current stances; not assessed")
    values = [ev.value for ev in stances.values() if ev.value is not None]
    value, text = _apply_rule(criterion, values, [ev.confidence for ev in stances.values()], ext)
    return _draft(criterion, value, targets, ext, text)


def _apply_rule(
    criterion: Criterion,
    values: list[ScaleValue],
    confidences: list[float | None],
    ext: dict[str, Any],
) -> tuple[ScaleValue | None, str]:
    rule, scale, n = criterion.decision_rule, criterion.scale, len(values)
    if rule == "median":
        return _median(scale, values), f"median of {n} current stances"
    if rule == "mean":
        return _mean(scale, values, confidences), f"confidence-weighted mean of {n} stances"
    if rule == "majority":
        winner, tie = _majority(scale, values)
        if tie:
            ext["tie"] = tie
            return None, f"majority tied between {len(tie)} values; unresolved"
        return winner, f"majority of {n} current stances"
    if rule == "chair":
        ext["fallback"] = "median" if scale.ordered else "none"
        if scale.ordered:
            return _median(scale, values), "no chair decision; median of current stances"
        return None, "no chair decision and no order to take a median; unresolved"
    return None, f"no decision rule; distribution of {n} stances recorded"


def _chair(criterion: Criterion, chair: LedgerEvent, ext: dict[str, Any]) -> LedgerEventDraft:
    if chair.value is None or not criterion.scale.contains(chair.value):
        raise ValidationFailed(
            f"chair decision {chair.event_id} on criterion {criterion.criterion_id!r} has "
            f"value {chair.value!r}, which is not on the criterion's {criterion.scale.kind} scale"
        )
    text = f"chair decision {chair.event_id} by {chair.speaker}"
    return _draft(criterion, chair.value, [chair.event_id], ext, text)


def _draft(
    criterion: Criterion,
    value: ScaleValue | None,
    targets: list[str],
    ext: dict[str, Any],
    text: str,
) -> LedgerEventDraft:
    return LedgerEventDraft(
        local_id=f"decision:{criterion.criterion_id}",
        kind="decision",
        targets=targets,
        criterion_id=criterion.criterion_id,
        text=text,
        value=value,
        ext=ext,
    )


def _median(scale: Scale, values: list[ScaleValue]) -> ScaleValue:
    ordered = sorted(values, key=scale.normalize)
    return ordered[(len(ordered) - 1) // 2]


def _mean(scale: Scale, values: list[ScaleValue], confidences: list[float | None]) -> ScaleValue:
    weights = [1.0 if c is None else c for c in confidences]
    if sum(weights) == 0:
        weights = [1.0] * len(values)
    position = sum(w * scale.normalize(v) for w, v in zip(weights, values, strict=True))
    return scale.denormalize(position / sum(weights))


def _majority(scale: Scale, values: list[ScaleValue]) -> tuple[ScaleValue | None, list[ScaleValue]]:
    counts = Counter(values)
    top = max(counts.values())
    leaders = [v for v, n in counts.items() if n == top]
    if len(leaders) == 1:
        return leaders[0], []
    key = scale.normalize if scale.ordered else str
    return None, sorted(leaders, key=key)
