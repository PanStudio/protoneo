"""Agreement statistics against published worked examples (T-3)."""

from __future__ import annotations

import pytest

from protoneo.ensemble.stats import agreement, iqr, krippendorff_alpha, lower_median

N = None
# Krippendorff (2011), "Computing Krippendorff's Alpha-Reliability": 4 observers, 12 units.
OBSERVERS = [
    [1, 2, 3, 3, 2, 1, 4, 1, 2, N, N, N],
    [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, N, 3],
    [N, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, N],
    [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, N],
]
# The reference example of the `krippendorff` package: 3 coders, 15 units.
CODERS = [
    [N, N, N, N, N, 3, 4, 1, 2, 1, 1, 3, 3, N, 3],
    [1, N, 2, 1, 3, 3, 4, 3, N, N, N, N, N, N, N],
    [N, N, 2, 1, 3, 4, 4, N, 2, 1, 1, 3, 3, N, 4],
]


@pytest.mark.parametrize(
    ("coders", "metric", "expected"),
    [(OBSERVERS, "nominal", 0.743), (OBSERVERS, "interval", 0.849),
     (CODERS, "nominal", 0.691), (CODERS, "interval", 0.811)],
)  # fmt: skip
def test_alpha_matches_published_examples(coders, metric, expected) -> None:  # type: ignore[no-untyped-def]
    alpha = krippendorff_alpha(list(zip(*coders, strict=True)), metric)
    assert alpha == pytest.approx(expected, abs=1e-3)


def test_median_iqr_agreement_by_hand() -> None:
    assert lower_median([2, 4, 3, 5]) == 3 and lower_median([None, 2]) == 2
    assert lower_median([True, False, True]) is True  # unordered: the value, not its text
    assert iqr([2, 3, 4]) == pytest.approx(1.0)  # inclusive quartiles 2.5 and 3.5
    assert iqr([1, 2, 3, 4, 5]) == pytest.approx(2.0)
    assert agreement([2, 3, 4], lo=1, hi=4) == pytest.approx(1 - 1 / 3)
    assert agreement(["a", "a", "b"], lo=None, hi=None) == pytest.approx(2 / 3)
    assert krippendorff_alpha([[3, 3], [3, 3]], "interval") is None  # no expected disagreement
