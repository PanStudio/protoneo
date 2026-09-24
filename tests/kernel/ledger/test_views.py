"""Ledger views, anonymization and queries (architecture §6.4, §6.5)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from protoneo.core.scale import Scale
from protoneo.core.spec import Citation, Criterion, ParticipantSpec
from protoneo.ledger.query import query
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent
from protoneo.ledger.views import LedgerView, Visibility, panelist_label

T0 = datetime(2026, 1, 1, tzinfo=UTC)
PANEL = [
    ParticipantSpec(
        participant_id=pid, kind="ai", role=role, model=model, capabilities={"assess", "respond"}
    )
    for pid, role, model in [
        ("p_alpha", "methodologist", "vendor/alpha-m1"),
        ("p_beta", "contrarian", "vendor/beta-m2"),
        ("p_gamma", "stylist", "vendor/gamma-m3"),
        ("p_delta", "statistician", "vendor/delta-m4"),
    ]
]
IDS = [p.participant_id for p in PANEL]
Q1 = Criterion(
    criterion_id="q1", title="Q1", scale=Scale(kind="ordinal", min=1, max=3, step=1,
    labels=["low", "mid", "high"]),
)  # fmt: skip


def ev(seq: int, kind: str, speaker: str, *targets: str, **kw: Any) -> LedgerEvent:
    kw.setdefault("verification", "not_applicable")
    return LedgerEvent(
        run_id="r1", seq=seq, event_id=f"e{seq}", local_id=f"l{seq}", kind=kind,
        speaker=speaker, targets=list(targets), created_at=T0, **kw,
    )  # fmt: skip


def view(events: list[LedgerEvent], viewer: str, vis: Visibility, **kw: Any) -> LedgerView:
    kw.setdefault("run_id", "r1")
    kw.setdefault("seed", 7)
    return LedgerView.build(
        reduce(events), viewer_id=viewer, visibility=vis, participants=PANEL, **kw
    )


CITE = [Citation(span_id="s3", quote="the method is described in section two")]
LEDGER = [
    ev(1, "claim", "p_alpha", text="The method is sound.", citations=CITE, verification="verified"),
    ev(2, "challenge", "p_beta", "e1", text="The baseline is missing.", verification="uncited"),
    ev(3, "question", "p_gamma", addressed_to=["p_alpha", "p_delta"], text="Which dataset?"),
    ev(4, "stance", "p_delta", "e1", criterion_id="q1", value=3, confidence=0.8, text="Solid."),
    ev(5, "support", "p_gamma", "e1", verification="verified", citations=CITE),
    ev(6, "note", "system", text="Round two."),
    ev(7, "answer", "p_alpha", "e2", text="See table three.", citations=CITE),
    ev(8, "retract", "p_delta", "e4", text="Withdrawn."),
]


@st.composite
def ledgers(draw: st.DrawFn) -> list[LedgerEvent]:
    speakers = [*IDS, "system"]
    kinds = ("claim", "challenge", "question", "note", "stance", "support")
    events: list[LedgerEvent] = []
    for seq in range(1, draw(st.integers(0, 25)) + 1):
        prior = [e.event_id for e in events]
        targets = draw(st.lists(st.sampled_from(prior), max_size=2, unique=True)) if prior else []
        addressed = draw(st.lists(st.sampled_from(IDS), max_size=2, unique=True))
        kind = draw(st.sampled_from(kinds))
        extra = {"criterion_id": "q1", "value": 2} if kind == "stance" else {}
        events.append(
            ev(
                seq,
                kind,
                draw(st.sampled_from(speakers)),
                *targets,
                addressed_to=addressed,
                **extra,
            )
        )
    return events


@settings(max_examples=150, deadline=None)
@given(ledgers(), st.sampled_from(IDS), st.integers(0, 30))
def test_blind_view_holds_only_own_events(
    events: list[LedgerEvent], viewer: str, as_of: int
) -> None:
    v = view(events, viewer, "blind", as_of_seq=as_of)
    assert all(e.speaker == viewer for e in v.events)
    assert [e.event_id for e in v.events] == [
        e.event_id for e in events if e.speaker == viewer and e.seq <= as_of
    ]
    others = {e.event_id for e in events if e.speaker != viewer}
    assert not any(v.is_visible(i) for i in others)
    assert all(e.speaker == viewer for e in query(v.state, view=v))
    for line in v.render([Q1]).splitlines():
        if line != "(no events)":
            assert line.split(" | ")[1] == "You"


@pytest.mark.parametrize("viewer", IDS)
def test_anonymized_render_leaks_no_identity(viewer: str) -> None:
    v = view(LEDGER, viewer, "anonymized")
    text = v.render([Q1]) + "\n" + v.render_open_items([Q1])
    assert len(v.render([Q1]).splitlines()) == len(LEDGER)
    for p in PANEL:
        assert p.model is not None and p.model.lower() not in text.lower()
        if p.participant_id != viewer:
            assert p.participant_id.lower() not in text.lower()
            assert p.role.lower() not in text.lower()


def test_open_view_shows_roles_but_never_models_or_ids() -> None:
    text = view(LEDGER, "p_alpha", "open").render([Q1])
    assert "(contrarian)" in text and "(stylist)" in text
    for p in PANEL:
        assert p.model is not None and p.model not in text
        if p.participant_id != "p_alpha":
            assert p.participant_id not in text


def test_render_digest_fields() -> None:
    v = view(LEDGER, "p_alpha", "anonymized")
    lines = v.render([Q1]).splitlines()
    beta, delta = v.label_for("p_beta"), v.label_for("p_delta")
    assert lines[0] == (
        "e1 | You | claim | verified | valid | The method is sound. "
        '| cites s3 "the method is described in section two"'
    )
    assert lines[1] == f"e2 | {beta} | challenge | uncited | valid, closed | re e1 | " + (
        "The baseline is missing."
    )
    assert f"to You,{delta}" in lines[2] and "valid, open" in lines[2]
    assert (
        lines[3] == f"e4 | {delta} | stance q1=3 (high) conf 0.80 | invalid by e8 | re e1 | Solid."
    )
    assert lines[5].startswith("e6 | system | note")
    assert v.render_open_items([Q1]).startswith("e3 | ")


def test_labels_are_seeded_stable_and_resolvable() -> None:
    a = view(LEDGER, "p_alpha", "anonymized")
    again = view(LEDGER, "p_alpha", "anonymized", as_of_seq=2)
    assert a.label_to_participant == again.label_to_participant
    labels = {a.label_for(p) for p in IDS if p != "p_alpha"}
    assert labels == {panelist_label(i) for i in range(3)}
    assert a.label_for("p_alpha") == "You" and a.label_for("system") == "system"
    seeds = {tuple(sorted(view(LEDGER, "p_alpha", "anonymized", seed=s).label_to_participant
                          .items())) for s in range(12)}  # fmt: skip
    assert len(seeds) > 1
    beta = a.label_for("p_beta")
    letter = beta.removeprefix("Panelist ")
    for spelled in (beta, beta.lower(), letter, letter.lower(), f"  {beta.upper()} ", "p_beta"):
        assert a.resolve_participant(spelled) == "p_beta"
    assert a.resolve_participant("you") == "p_alpha"
    assert a.resolve_participant("Panelist Q") is None
    assert [panelist_label(i) for i in (0, 25, 26, 27, 52)] == [
        "Panelist A", "Panelist Z", "Panelist AA", "Panelist AB", "Panelist BA",
    ]  # fmt: skip


def test_as_of_truncates_and_judges_status_at_that_point() -> None:
    v = view(LEDGER, "p_gamma", "anonymized", as_of_seq=5)
    assert v.seq == 5 and [e.seq for e in v.events] == [1, 2, 3, 4, 5]
    assert v.state.is_valid("e4") and v.state.is_open("e2")
    assert "e8" not in v.state


def test_query_filters_and_respects_the_view() -> None:
    state = reduce(LEDGER)
    assert [e.event_id for e in query(state, kind="claim")] == ["e1"]
    assert [e.event_id for e in query(state, kind={"challenge", "question"}, open=True)] == ["e3"]
    assert [e.event_id for e in query(state, kind="challenge", open=True, as_of=6)] == ["e2"]
    assert [e.event_id for e in query(state, criterion_id="q1", valid=False)] == ["e4"]
    assert [e.event_id for e in query(state, criterion_id="q1", valid=True, as_of=7)] == ["e4"]
    assert [e.event_id for e in query(state, trusted=False)] == ["e2", "e4"]
    assert [e.event_id for e in query(state, speaker="system")] == ["e6"]
    tagged = reduce([ev(1, "claim", "p_alpha", tags=["x"]), ev(2, "claim", "p_beta", tags=["y"])])
    assert [e.event_id for e in query(tagged, tags={"y", "z"})] == ["e2"]

    v = view(LEDGER, "p_gamma", "anonymized", as_of_seq=6)
    beta = v.label_for("p_beta")
    assert [e.event_id for e in query(state, view=v, speaker=beta.lower())] == ["e2"]
    assert [e.event_id for e in query(state, view=v, speaker="You")] == ["e3", "e5"]
    assert query(state, view=v, speaker="Panelist Q") == []
    assert [e.event_id for e in query(state, view=v, kind="answer")] == []
    blind = view(LEDGER, "p_gamma", "blind")
    assert [e.event_id for e in query(state, view=blind)] == ["e3", "e5"]
