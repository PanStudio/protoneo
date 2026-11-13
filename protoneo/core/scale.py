"""Criterion scales: what values a stance or decision may take.

One ``Scale`` model covers five kinds:

- ``numeric``: a number in ``[min, max]``, on the ``step`` grid when a step is set.
- ``ordinal``: ordered levels. Either numeric levels ``min, min+step, ..., max``
  with optional ``labels`` (one per level), or labels alone, in which case the
  values are the label strings in their listed order.
- ``categorical``: one of ``options``. Unordered.
- ``boolean``: ``True`` or ``False``. Ordered, with ``False`` below ``True``. Optional
  ``labels`` name the two values, the label for ``False`` first.
- ``text``: any string. Unordered.

``contains`` checks that a value is on-scale. For ordered kinds, ``normalize``
maps a value into ``[0, 1]`` so spreads are comparable across criteria, and
``denormalize`` maps a position back to the nearest on-scale value.
"""

from __future__ import annotations

import math
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

__all__ = ["Scale", "ScaleKind", "ScaleValue"]

ScaleKind = Literal["numeric", "ordinal", "categorical", "boolean", "text"]
ScaleValue = float | int | str | bool

_EPS = 1e-9


class Scale(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: ScaleKind
    min: float | None = None
    max: float | None = None
    step: float | None = None
    labels: list[str] = []
    options: list[str] = []

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        problems = _check(self)
        if problems:
            raise ValueError(f"inconsistent {self.kind} scale: " + "; ".join(problems))
        return self

    @property
    def ordered(self) -> bool:
        """True if values have an order and ``normalize`` applies."""
        return self.kind in ("numeric", "ordinal", "boolean")

    @property
    def is_label_ordinal(self) -> bool:
        return self.kind == "ordinal" and self.min is None

    def levels(self) -> list[ScaleValue] | None:
        """Every allowed value in order, or ``None`` when the set is unbounded."""
        if self.kind == "boolean":
            return [False, True]
        if self.kind == "categorical":
            return list(self.options)
        if self.is_label_ordinal:
            return list(self.labels)
        if self.kind in ("numeric", "ordinal") and self.step is not None:
            return [self._level_value(k) for k in range(self._level_count())]
        return None

    def contains(self, value: object) -> bool:
        """True if ``value`` is on this scale (type, range, step or option)."""
        if self.kind == "text":
            return isinstance(value, str)
        if self.kind == "boolean":
            return isinstance(value, bool)
        if self.kind == "categorical":
            return isinstance(value, str) and value in self.options
        if self.is_label_ordinal:
            return isinstance(value, str) and value in self.labels
        return self._numeric_contains(value)

    def normalize(self, value: ScaleValue) -> float:
        """Position of ``value`` in ``[0, 1]``. Raises ``ValueError`` if off-scale or unordered."""
        if not self.ordered:
            raise ValueError(f"a {self.kind} scale has no order to normalize against")
        if not self.contains(value):
            raise ValueError(f"value {value!r} is not on this {self.kind} scale")
        if self.kind == "boolean":
            return 1.0 if value else 0.0
        if self.is_label_ordinal:
            return self.labels.index(str(value)) / (len(self.labels) - 1)
        lo, hi = self._bounds()
        return (float(value) - lo) / (hi - lo)

    def denormalize(self, position: float) -> ScaleValue:
        """The on-scale value nearest to ``position`` in ``[0, 1]`` (clamped, halves round up)."""
        if not self.ordered:
            raise ValueError(f"a {self.kind} scale has no order to denormalize against")
        t = min(1.0, max(0.0, position))
        if self.kind == "boolean":
            return t >= 0.5
        if self.is_label_ordinal:
            return self.labels[math.floor(t * (len(self.labels) - 1) + 0.5)]
        if self.step is None:
            lo, hi = self._bounds()
            return lo + t * (hi - lo)
        return self._level_value(math.floor(t * (self._level_count() - 1) + 0.5))

    def label_for(self, value: ScaleValue) -> str | None:
        """The display label of an ordinal or boolean value, if the scale has labels."""
        if self.kind not in ("ordinal", "boolean") or not self.labels or not self.contains(value):
            return None
        if self.kind == "boolean":
            return self.labels[int(bool(value))]
        if self.is_label_ordinal:
            return str(value)
        return self.labels[self._level_index(float(value))]

    def _bounds(self) -> tuple[float, float]:
        assert self.min is not None and self.max is not None
        return self.min, self.max

    def _level_count(self) -> int:
        lo, hi = self._bounds()
        assert self.step is not None
        return round((hi - lo) / self.step) + 1

    def _level_index(self, value: float) -> int:
        lo, _ = self._bounds()
        assert self.step is not None
        return round((value - lo) / self.step)

    def _level_value(self, index: int) -> float | int:
        lo, _ = self._bounds()
        assert self.step is not None
        value = lo + index * self.step
        if lo.is_integer() and self.step.is_integer():
            return round(value)
        return round(value, 12)

    def _numeric_contains(self, value: object) -> bool:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        v = float(value)
        lo, hi = self._bounds()
        if not math.isfinite(v) or v < lo - _EPS or v > hi + _EPS:
            return False
        if self.step is None:
            return True
        k = (v - lo) / self.step
        return abs(k - round(k)) <= _EPS * max(1.0, abs(k))


def _check(scale: Scale) -> list[str]:
    has_range = scale.min is not None or scale.max is not None or scale.step is not None
    if scale.kind == "boolean":
        if has_range or scale.options:
            return ["takes no min, max, step or options"]
        if scale.labels and len(scale.labels) != 2:
            return [f"{len(scale.labels)} labels for 2 values; give the false label, then the true"]
        return _check_labels(scale.labels) if scale.labels else []
    if scale.kind == "text":
        if has_range or scale.labels or scale.options:
            return ["takes no min, max, step, labels or options"]
        return []
    if scale.kind == "categorical":
        return _check_categorical(scale, has_range)
    if scale.options:
        return ["options apply only to categorical scales"]
    if scale.kind == "numeric":
        return (["labels apply only to ordinal scales"] if scale.labels else []) + _check_range(
            scale, step_required=False
        )
    if not has_range:
        return _check_labels(scale.labels)
    problems = _check_range(scale, step_required=True)
    if not problems and scale.labels:
        count = scale._level_count()
        if len(scale.labels) != count:
            problems.append(f"{len(scale.labels)} labels for {count} levels")
        problems += _check_labels(scale.labels)
    return problems


def _check_categorical(scale: Scale, has_range: bool) -> list[str]:
    problems = []
    if has_range or scale.labels:
        problems.append("takes options only")
    if len(scale.options) < 2:
        problems.append("needs at least two options")
    if len(set(scale.options)) != len(scale.options) or any(not o for o in scale.options):
        problems.append("options must be unique and non-empty")
    return problems


def _check_labels(labels: list[str]) -> list[str]:
    problems = []
    if len(labels) < 2:
        problems.append("needs at least two labels")
    if len(set(labels)) != len(labels) or any(not label for label in labels):
        problems.append("labels must be unique and non-empty")
    return problems


def _check_range(scale: Scale, *, step_required: bool) -> list[str]:
    lo, hi, step = scale.min, scale.max, scale.step
    if lo is None or hi is None:
        return ["needs both min and max"]
    if not (math.isfinite(lo) and math.isfinite(hi)) or lo >= hi:
        return ["needs finite min < max"]
    if step is None:
        return ["needs a step"] if step_required else []
    if not math.isfinite(step) or step <= 0:
        return ["step must be positive"]
    k = (hi - lo) / step
    if abs(k - round(k)) > _EPS * max(1.0, k):
        return ["max - min must be a whole number of steps"]
    return []
