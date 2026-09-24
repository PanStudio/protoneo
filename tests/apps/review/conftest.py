"""A synthetic adaptive_venue run shared by the review tests.

Ledger (visible to everyone):
e1 claim p_technical #weakness (verified), e2 stance p_technical overall_merit=2,
e3 claim p_skeptic #weakness (verified), e4 stance p_skeptic overall_merit=4,
e5 challenge p_novelty -> e1 to p_technical (verified, open),
e6 claim p_clarity #strength (verified), e7 question p_skeptic to p_technical (open).

overall_merit is a criterion crux (2 vs 4) and e1 is a claim crux (open e5).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

from apps.review.policy import load_prompt
from apps.review.programs import Program, load_program
from protoneo.core.spec import Citation, ParticipantSpec, RunSpec
from protoneo.core.turns import TurnKind, TurnRequest
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent
from protoneo.ledger.views import LedgerView, Visibility

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def spec_for(program: Program) -> RunSpec:
    """A RunSpec with one AI participant ``p_<role_id>`` per program role."""
    participants = [
        ParticipantSpec(
            participant_id=f"p_{r.role_id}", kind="ai", role=r.display_role,
            persona=load_prompt(r.persona_file), model="m/test", capabilities=r.capabilities,
        )
        for r in program.panel
    ]  # fmt: skip
    return RunSpec(
        app="review", criteria=program.criteria, participants=participants,
        protocol=program.protocol, policy="review", confidentiality=program.confidentiality,
    )  # fmt: skip


SPEC = spec_for(load_program("adaptive_venue"))


def _ev(seq: int, kind: str, speaker: str, *targets: str, **kw: Any) -> LedgerEvent:
    kw.setdefault("verification", "not_applicable")
    return LedgerEvent(
        run_id="r1", seq=seq, event_id=f"e{seq}", local_id=f"l{seq}", kind=kind,
        speaker=speaker, targets=list(targets), created_at=T0, **kw,
    )  # fmt: skip


def _cite(quote: str) -> list[Citation]:
    return [Citation(span_id="src_x:s:3", quote=quote, status="verified")]


LEDGER = [
    _ev(1, "claim", "p_technical", text="The headline gain has no variance reported.",
        tags=["weakness"], citations=_cite("a 2.1x gain"), verification="verified"),
    _ev(2, "stance", "p_technical", criterion_id="overall_merit", value=2, confidence=0.7,
        text="Evaluation gaps."),
    _ev(3, "claim", "p_skeptic", text="Scale claims are not measured.", tags=["weakness"],
        citations=_cite("scales to any size"), verification="verified"),
    _ev(4, "stance", "p_skeptic", criterion_id="overall_merit", value=4, confidence=0.5,
        text="Useful idea."),
    _ev(5, "challenge", "p_novelty", "e1", addressed_to=["p_technical"],
        text="Table 2 reports three runs.", citations=_cite("three runs"),
        verification="verified"),
    _ev(6, "claim", "p_clarity", text="The design section is easy to follow.",
        tags=["strength"], citations=_cite("we describe the design"), verification="verified"),
    _ev(7, "question", "p_skeptic", addressed_to=["p_technical"], text="Which workload?"),
]  # fmt: skip
STATE = reduce(LEDGER)


def view_for(viewer: str, visibility: Visibility = "anonymized") -> LedgerView:
    return LedgerView.build(
        STATE, viewer_id=viewer, visibility=visibility, participants=SPEC.participants,
        run_id="r1", seed=7,
    )  # fmt: skip


def request_for(kind: TurnKind, speaker: str, visibility: Visibility) -> TurnRequest:
    return TurnRequest(
        turn_id="t1", participant_id=speaker, kind=kind, phase=kind.value, round=0,
        visibility=visibility, as_of_seq=STATE.seq, protocol_path="sequence",
        require_basis_for_change=kind is TurnKind.RESPOND,
    )  # fmt: skip


@pytest.fixture
def spec() -> RunSpec:
    return SPEC


@pytest.fixture
def make_view() -> Callable[..., LedgerView]:
    return view_for


@pytest.fixture
def make_req() -> Callable[..., TurnRequest]:
    return request_for


@pytest.fixture
def build_spec() -> Callable[[Program], RunSpec]:
    return spec_for
