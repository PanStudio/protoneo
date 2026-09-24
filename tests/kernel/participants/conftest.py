"""A small run shared by the participant tests.

Ledger: e1 claim by p_b (verified), e2 question by p_c addressed to p_a.
Source: three spans, s:0 heading, s:1 and s:2 text.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import pytest

from protoneo.core.scale import Scale
from protoneo.core.spec import (
    Citation,
    Criterion,
    ParticipantSpec,
    ProtocolSpec,
    RunSpec,
    Span,
)
from protoneo.core.turns import AgendaItem, TurnKind, TurnRequest
from protoneo.ledger.reducer import reduce
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEvent
from protoneo.participants import TurnContext
from protoneo.policy import GenericPolicy, Policy
from protoneo.store import Store
from protoneo.tools.registry import default_tool_registry

T0 = datetime(2026, 1, 1, tzinfo=UTC)
MODEL = "local/model-x"
PERSONA = "You weigh evidence about storage systems with care."
SPAN_TEXTS = [
    "# Intro",
    "Alpha systems store checkpoints every ten minutes.",
    "We measure throughput on four nodes with a mixed workload.",
]
SPANS = [
    Span(source_id="src1", span_id=f"sp_{i}", seq=i, kind="heading" if i == 0 else "text",
         text=t)
    for i, t in enumerate(SPAN_TEXTS)
]  # fmt: skip


def participant(pid: str, *, tools: list[str] | None = None) -> ParticipantSpec:
    return ParticipantSpec(
        participant_id=pid, kind="ai", role="member", persona=PERSONA, model=MODEL,
        tools=tools or [], capabilities={"assess", "respond"},
    )  # fmt: skip


def run_spec(*panel: ParticipantSpec) -> RunSpec:
    return RunSpec(
        app="generic",
        sources=["src1"],
        criteria=[
            Criterion(
                criterion_id="q1", title="Soundness", description="Is the method sound?",
                scale=Scale(kind="ordinal", min=1, max=4, step=1,
                            labels=["weak", "fair", "good", "strong"]),
            ),
        ],
        participants=list(panel),
        protocol=ProtocolSpec(name="independent"),
        policy="generic",
        seed=11,
    )  # fmt: skip


def ledger() -> LedgerState:
    events = [
        LedgerEvent(
            run_id="r1", seq=1, event_id="e1", local_id="c1", kind="claim", speaker="p_b",
            text="Checkpoints are frequent.", verification="verified", created_at=T0,
            citations=[Citation(span_id="sp_1", quote="store checkpoints", status="verified")],
        ),
        LedgerEvent(
            run_id="r1", seq=2, event_id="e2", local_id="q1", kind="question", speaker="p_c",
            addressed_to=["p_a"], text="How many nodes were used?",
            verification="not_applicable", created_at=T0,
        ),
    ]  # fmt: skip
    return reduce(events)


@pytest.fixture
def turn_request() -> TurnRequest:
    return request()


def request(kind: TurnKind = TurnKind.ASSESS) -> TurnRequest:
    return TurnRequest(
        turn_id="t_1", participant_id="p_a", kind=kind, phase="independent", round=0,
        agenda=[AgendaItem(kind="criterion", ref="q1"), AgendaItem(kind="event", ref="e1")],
        visibility="anonymized", as_of_seq=2, instructions="Assess the source.",
        protocol_path="independent",
    )  # fmt: skip


@pytest.fixture
def make_ctx() -> Callable[..., TurnContext]:
    def build(
        *,
        policy: Policy | None = None,
        tools: list[str] | None = None,
        store: Store | None = None,
        spans: list[Span] | None = None,
        on_token: Callable[[str], None] | None = None,
    ) -> TurnContext:
        me = participant("p_a", tools=tools)
        spec = run_spec(me, participant("p_b"), participant("p_c"))
        return TurnContext(
            run_id="r1", spec=spec, participant=me, ledger=ledger(),
            spans=SPANS if spans is None else spans, store=store,
            policy=policy or GenericPolicy(), tools=default_tool_registry(), on_token=on_token,
        )  # fmt: skip

    return build
