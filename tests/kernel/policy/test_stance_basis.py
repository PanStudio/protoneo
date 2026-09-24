"""The stance basis rule (I-9, D-07): a changed stance needs a new, trusted, non-stance basis.

p_a's previous stance on q1 is e2 (value 2). See conftest for the ledger.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from protoneo.ledger.types import LedgerEventDraft

Check = Callable[..., list[str]]


def stance(value: Any, *targets: str) -> LedgerEventDraft:
    return LedgerEventDraft(
        local_id="s1", kind="stance", criterion_id="q1", value=value, confidence=0.7,
        targets=list(targets),
    )  # fmt: skip


def test_change_citing_only_another_stance_is_rejected(check: Check) -> None:
    problems = check([stance(4, "e5")], basis=True)
    assert len(problems) == 1
    assert "s1 (stance)" in problems[0] and "Stances never count" in problems[0]


def test_change_citing_newer_trusted_challenge_is_accepted(check: Check) -> None:
    assert check([stance(3, "e4")], basis=True) == []


def test_change_citing_older_event_is_rejected(check: Check) -> None:
    assert check([stance(3, "e1")], basis=True)


def test_unchanged_stance_needs_no_basis(check: Check) -> None:
    assert check([stance(2)], basis=True) == []


def test_first_stance_needs_no_basis(check: Check) -> None:
    assert check([stance(1)], speaker="p_c", basis=True) == []


@pytest.mark.parametrize(
    ("targets", "why"),
    [
        (("e6",), "untrusted claim"),
        (("e9",), "the speaker's own claim"),
        (("c1",), "a same-turn draft"),
    ],
)
def test_change_without_valid_basis_is_rejected(
    check: Check, targets: tuple[str, ...], why: str
) -> None:
    own = LedgerEventDraft(local_id="c1", kind="claim", text="Mine.")
    assert check([own, stance(3, *targets)], basis=True), why


def test_one_valid_basis_among_targets_is_enough(check: Check) -> None:
    assert check([stance(3, "e5", "e6", "e7")], basis=True) == []


def test_rule_is_off_unless_requested(check: Check) -> None:
    assert check([stance(4, "e5")], basis=False) == []
