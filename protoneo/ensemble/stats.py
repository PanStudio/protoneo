"""Agreement statistics for ensembles (§11): lower median, IQR, agreement, Krippendorff's alpha.

Alpha uses the coincidence-matrix formulation (Krippendorff 2011, "Computing
Krippendorff's Alpha-Reliability"), in house per T-3. Units with fewer than two
pairable values drop out. Alpha is ``None`` when it is undefined: fewer than two
pairable values, or no expected disagreement because every value is the same.
"""

from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Sequence
from itertools import permutations
from typing import Any, Literal

__all__ = ["Metric", "agreement", "iqr", "krippendorff_alpha", "lower_median"]

Metric = Literal["nominal", "interval"]


def _numbers(values: Sequence[Any]) -> list[float] | None:
    present = [v for v in values if v is not None]
    if not present or any(isinstance(v, bool) or not isinstance(v, int | float) for v in present):
        return None
    return [float(v) for v in present]


def lower_median(values: Sequence[Any]) -> Any:
    """The median of the values present; with an even count, the lower middle value, as the
    kernel's ``median`` decision rule does. Unordered values give the most frequent one."""
    present = [v for v in values if v is not None]
    if not present:
        return None
    numbers = _numbers(present)
    if numbers is None:
        top = Counter(map(str, present)).most_common(1)[0][0]
        return next(v for v in present if str(v) == top)
    return statistics.median_low(numbers)


def iqr(values: Sequence[Any]) -> float | None:
    """Q3 minus Q1 by the inclusive method (linear interpolation between order statistics)."""
    numbers = _numbers(values)
    if numbers is None or len(numbers) < 2:
        return 0.0 if numbers else None
    q1, _, q3 = statistics.quantiles(numbers, n=4, method="inclusive")
    return q3 - q1


def agreement(values: Sequence[Any], *, lo: float | None, hi: float | None) -> float | None:
    """1 minus the IQR as a share of the scale for numbers; the modal share otherwise."""
    present = [v for v in values if v is not None]
    if not present:
        return None
    spread = iqr(present)
    if spread is not None and lo is not None and hi is not None and hi > lo:
        return max(0.0, 1.0 - spread / (hi - lo))
    return Counter(map(str, present)).most_common(1)[0][1] / len(present)


def _delta(a: Any, b: Any, metric: Metric) -> float:
    if metric == "nominal":
        return 0.0 if a == b else 1.0
    return (float(a) - float(b)) ** 2


def krippendorff_alpha(units: Sequence[Sequence[Any]], metric: Metric) -> float | None:
    """Alpha for ``units``, each the values its coders gave (``None`` where one gave none)."""
    pairable = [[v for v in unit if v is not None] for unit in units]
    pairable = [u for u in pairable if len(u) >= 2]
    n = sum(len(u) for u in pairable)
    if n < 2:
        return None
    coincidences: dict[tuple[Any, Any], float] = {}
    for unit in pairable:
        weight = 1.0 / (len(unit) - 1)
        for a, b in permutations(unit, 2):
            coincidences[(a, b)] = coincidences.get((a, b), 0.0) + weight
    marginals: dict[Any, float] = {}
    for (a, _b), count in coincidences.items():
        marginals[a] = marginals.get(a, 0.0) + count
    observed = sum(c * _delta(a, b, metric) for (a, b), c in coincidences.items())
    values = list(marginals)
    expected = sum(
        marginals[a] * marginals[b] * _delta(a, b, metric) for a in values for b in values
    ) / (n - 1)
    if expected == 0:
        return None
    return 1.0 - observed / expected
