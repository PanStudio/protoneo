"""A small ledger and spec shared by the policy tests.

Ledger (all trusted unless noted):
e1 claim p_b (verified), e2 stance p_a q1=2, e3 claim p_a (verified),
e4 challenge p_b -> e3, e5 stance p_b q1=4, e6 claim p_c (unverified, untrusted),
e7 correction p_c -> e3, e8 question p_c to p_a, e9 claim p_a (verified).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

import pytest

from protoneo.core.scale import Scale
from protoneo.core.spec import Criterion, ParticipantSpec, ProtocolSpec, RunSpec
from protoneo.core.turns import TurnKind, TurnRequest
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent, LedgerEventDraft
from protoneo.ledger.views import LedgerView, Visibility
from protoneo.policy import validate_drafts

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def _p(pid: str, *caps: str) -> ParticipantSpec:
    return ParticipantSpec(
        participant_id=pid, kind="ai", role="member", model="m/x", capabilities=set(caps)
    )


PANEL = [
    _p("p_a", "assess", "respond"),
    _p("p_b", "assess", "respond"),
    _p("p_c", "assess", "respond"),
    _p("p_chair", "synthesize", "adjudicate"),
]
SPEC = RunSpec(
    app="generic",
    criteria=[
        Criterion(criterion_id="q1", title="Q1", scale=Scale(kind="ordinal", min=1, max=4, step=1)),
        Criterion(
            criterion_id="q2", title="Q2", decision_rule="chair",
            scale=Scale(kind="categorical", options=["x", "y"]),
        ),
    ],
    participants=PANEL,
    protocol=ProtocolSpec(name="independent"),
    policy="generic",
)  # fmt: skip


def _ev(seq: int, kind: str, speaker: str, *targets: str, **kw: Any) -> LedgerEvent:
    kw.setdefault("verification", "not_applicable")
    return LedgerEvent(
        run_id="r1", seq=seq, event_id=f"e{seq}", local_id=f"l{seq}", kind=kind,
        speaker=speaker, targets=list(targets), created_at=T0, **kw,
    )  # fmt: skip


LEDGER = [
    _ev(1, "claim", "p_b", text="Older claim by B.", verification="verified"),
    _ev(2, "stance", "p_a", criterion_id="q1", value=2, confidence=0.6),
    _ev(3, "claim", "p_a", text="Claim by A.", verification="verified"),
    _ev(4, "challenge", "p_b", "e3", addressed_to=["p_a"], text="B disputes e3."),
    _ev(5, "stance", "p_b", criterion_id="q1", value=4, confidence=0.9),
    _ev(6, "claim", "p_c", text="Unverified claim by C.", verification="unverified"),
    _ev(7, "correction", "p_c", "e3", text="C corrects e3."),
    _ev(8, "question", "p_c", addressed_to=["p_a"], text="Which setting?"),
    _ev(9, "claim", "p_a", text="Newer claim by A.", verification="verified"),
]
STATE = reduce(LEDGER, adjudicators=["p_chair"])


@pytest.fixture
def spec() -> RunSpec:
    return SPEC


@pytest.fixture
def make_view() -> Callable[..., LedgerView]:
    def build(viewer: str = "p_a", visibility: Visibility = "open") -> LedgerView:
        return LedgerView.build(
            STATE, viewer_id=viewer, visibility=visibility, participants=PANEL,
            run_id="r1", seed=3,
        )  # fmt: skip

    return build


@pytest.fixture
def make_req() -> Callable[..., TurnRequest]:
    def build(kind: TurnKind, *, speaker: str = "p_a", basis: bool = False) -> TurnRequest:
        return TurnRequest(
            turn_id="t1", participant_id=speaker, kind=kind, phase="p", round=0,
            visibility="open", as_of_seq=STATE.seq, protocol_path="independent",
            require_basis_for_change=basis,
        )  # fmt: skip

    return build


@pytest.fixture
def check(
    make_view: Callable[..., LedgerView], make_req: Callable[..., TurnRequest]
) -> Callable[..., list[str]]:
    """``check(drafts, kind=..., speaker=..., basis=..., visibility=...)`` returns violations."""

    def run(
        drafts: Sequence[LedgerEventDraft],
        *,
        kind: TurnKind = TurnKind.RESPOND,
        speaker: str = "p_a",
        basis: bool = False,
        visibility: Visibility = "open",
    ) -> list[str]:
        req = make_req(kind, speaker=speaker, basis=basis)
        view = make_view(speaker, visibility)
        return validate_drafts(drafts, req, view, SPEC, speaker=speaker)

    return run
