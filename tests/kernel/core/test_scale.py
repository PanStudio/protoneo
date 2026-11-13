"""Scale membership and normalization, which crux detection and metrics rely on."""

from __future__ import annotations

import pytest

from protoneo.core.scale import Scale


def test_numeric_with_step() -> None:
    s = Scale(kind="numeric", min=1, max=10, step=0.5)
    assert s.contains(1) and s.contains(9.5) and s.contains(10.0)
    assert not s.contains(9.7)
    assert not s.contains(0.5)
    assert not s.contains(True)
    assert not s.contains("5")
    assert s.normalize(1) == 0.0 and s.normalize(10) == 1.0
    assert s.denormalize(0.5) == 5.5
    assert s.denormalize(2.0) == 10.0


def test_numeric_without_step_is_continuous() -> None:
    s = Scale(kind="numeric", min=0, max=1)
    assert s.contains(0.123) and s.levels() is None
    assert s.denormalize(0.25) == 0.25


def test_integer_levels_come_back_as_ints() -> None:
    s = Scale(kind="ordinal", min=1, max=4, step=1, labels=["r", "wr", "wa", "a"])
    assert s.levels() == [1, 2, 3, 4]
    assert s.normalize(4) == 1.0
    assert s.denormalize(0.5) == 3  # 2.5 rounds half up
    assert s.label_for(2) == "wr"
    assert s.label_for(2.5) is None


def test_label_ordinal() -> None:
    s = Scale(kind="ordinal", labels=["low", "mid", "high"])
    assert s.contains("mid") and not s.contains(1)
    assert s.normalize("mid") == 0.5
    assert s.denormalize(0.9) == "high"
    assert s.label_for("low") == "low"


def test_boolean() -> None:
    s = Scale(kind="boolean")
    assert s.contains(False) and not s.contains(0)
    assert s.normalize(True) == 1.0
    assert s.denormalize(0.5) is True
    assert s.label_for(True) is None


def test_boolean_labels_name_false_then_true() -> None:
    s = Scale(kind="boolean", labels=["No (theory only)", "Yes (has results)"])
    assert s.label_for(False) == "No (theory only)" and s.label_for(True) == "Yes (has results)"
    assert s.label_for(1) is None
    with pytest.raises(ValueError, match="3 labels for 2 values"):
        Scale(kind="boolean", labels=["no", "maybe", "yes"])


@pytest.mark.parametrize(
    "scale", [Scale(kind="categorical", options=["a", "b"]), Scale(kind="text")]
)
def test_unordered_scales_refuse_normalize(scale: Scale) -> None:
    assert not scale.ordered
    with pytest.raises(ValueError, match="no order"):
        scale.normalize("a")


def test_off_scale_value_refuses_normalize() -> None:
    with pytest.raises(ValueError, match="not on this"):
        Scale(kind="numeric", min=1, max=5).normalize(6)


def test_categorical_membership() -> None:
    s = Scale(kind="categorical", options=["go", "stop"])
    assert s.contains("go") and not s.contains("maybe")
    assert s.levels() == ["go", "stop"]
