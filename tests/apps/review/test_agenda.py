"""The agenda gate (D-36): an agenda from the ledger alone, and picks that scope the debate."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import httpx
import pytest

from apps.review.agenda import AgendaItem, build_agenda
from apps.review.agenda.build import cut_qualifier
from apps.review.api.agenda import _question, _scope_note
from apps.review.jobs import LaunchRequest, launch
from apps.review.manifest import ReviewApp
from protoneo.api.factory import create_app
from protoneo.core.scale import Scale
from protoneo.core.spec import Citation, Criterion
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import build_context
from protoneo.sources.parsers import IngestOptions, parse

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
PREFIX = "/api/v1/apps/review"


@pytest.mark.asyncio
async def test_agenda_comes_from_the_ledger_and_picks_scope_the_debate(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch,
    review_responder: Callable[[LLMRequest], dict[str, Any]],
) -> None:  # fmt: skip
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    llm = ScriptedLLM(default=review_responder)
    ctx = await build_context(
        lineup_home, llm, manifests=[ReviewApp().manifest()], lineup="synthetic", parse_fn=parse,
    )  # fmt: skip
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
            job = await launch(ctx, LaunchRequest(
                source_ids=[source.source_id], program_id="adaptive_venue", role="author",
                chair=True, gates=["assessments"],
            ))  # fmt: skip
            await ctx.runs.executor.wait(job.run_id)
            before_calls = len(llm.calls)
            state = await ctx.runs.state(job.run_id)
            panel = [p.participant_id for p in state.spec.participants
                     if "respond" in p.capabilities]  # fmt: skip
            built = build_agenda(state.ledger, state.spec.criteria, panel)
            assert built and built == build_agenda(state.ledger, state.spec.criteria, panel)
            assert len(llm.calls) == before_calls
            picks = [i for i in built if i.selected and i.kind in ("weakness", "strength")]
            assert {i.kind for i in picks} == {"weakness", "strength"}
            assert all(i.quote and i.span_id and i.ask for i in picks)
            assert not any(i.kind == "reject_case" for i in built)

            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:  # fmt: skip
                view = (await client.get(f"{PREFIX}/jobs/{job.job_id}/agenda")).json()
                assert view["gate_open"] and view["items"]
                sent = await client.post(
                    f"{PREFIX}/jobs/{job.job_id}/agenda/continue",
                    json={"selected": [i.item_id for i in picks]},
                )
                assert sent.status_code == 202, sent.text
            await ctx.runs.executor.wait(job.run_id)
            turns = await ctx.store.turns.list_for_run(job.run_id)
    finally:
        await ctx.close()
    debated = {t.participant_id for t in turns if t.phase == "debate"}
    assert debated == {p for i in picks for p in i.ask}


def test_default_pick_is_the_seat_lowest_across_its_own_criteria() -> None:
    def scale(hi: int) -> Scale:
        return Scale(kind="numeric", min=1, max=hi, step=1)

    criteria = [
        Criterion(criterion_id="c_a", title="Novelty", description="", scale=scale(5)),
        Criterion(criterion_id="c_b", title="Clarity", description="", scale=scale(10)),
    ]
    rows: list[tuple[str, str, str | None, int | None]] = [
        ("p1", "claim", None, None), ("p2", "claim", None, None), ("p3", "claim", None, None),
        ("p1", "stance", "c_a", 2), ("p2", "stance", "c_b", 3),
        ("p3", "stance", "c_b", 1), ("p3", "stance", "c_b", 10),
    ]  # fmt: skip
    events = [
        LedgerEvent(
            run_id="r", seq=n, event_id=f"e{n}", local_id=f"l{n}", kind=kind, speaker=seat,
            text="reason", tags=["reject_case"] if kind == "claim" else [],
            criterion_id=crit, value=value, created_at=datetime(2026, 1, 1, tzinfo=UTC),
            verification="verified" if kind == "claim" else "not_applicable",
        )
        for n, (seat, kind, crit, value) in enumerate(rows, start=1)
    ]  # fmt: skip
    built = build_agenda(reduce(events), criteria, ["p1", "p2", "p3"])
    picked = [i.speakers[0] for i in built if i.kind == "reject_case" and i.selected]
    assert picked == ["p2"]


def test_the_default_pick_skips_a_case_whose_numbers_failed_the_check() -> None:
    scale = Scale(kind="numeric", min=1, max=5, step=1)
    criteria = [Criterion(criterion_id="c", title="Merit", description="", scale=scale)]

    def events(lowest_checked: bool) -> list[LedgerEvent]:
        rows = [("p1", 1, lowest_checked), ("p2", 2, True), ("p3", 4, True)]
        out = []
        for n, (seat, score, checked) in enumerate(rows):
            c, s = 2 * n + 1, 2 * n + 2
            out += [
                LedgerEvent(
                    run_id="r", seq=c, event_id=f"e{c}", local_id=f"l{c}", kind="claim",
                    speaker=seat, text="reason", tags=["reject_case"],
                    created_at=datetime(2026, 1, 1, tzinfo=UTC),
                    verification="verified" if checked else "partially_verified",
                    ext={} if checked else {"unsupported_numbers": ["100"]},
                ),
                LedgerEvent(
                    run_id="r", seq=s, event_id=f"e{s}", local_id=f"l{s}", kind="stance",
                    speaker=seat, text="", criterion_id="c", value=score,
                    created_at=datetime(2026, 1, 1, tzinfo=UTC), verification="not_applicable",
                ),
            ]  # fmt: skip
        return out

    def picked(evs: list[LedgerEvent]) -> list[str]:
        built = build_agenda(reduce(evs), criteria, ["p1", "p2", "p3"])
        return [i.speakers[0] for i in built if i.kind == "reject_case" and i.selected]

    assert picked(events(lowest_checked=False)) == ["p2"]
    assert picked(events(lowest_checked=True)) == ["p1"]
    every_case_failed = [
        e.model_copy(update={"verification": "partially_verified"}) if e.kind == "claim" else e
        for e in events(lowest_checked=False)
    ]
    assert picked(every_case_failed) == ["p1"]


RELATED = (
    "TensorFlow Fold [33] provides some support for dynamic task graphs, as well as MXNet "
    "through its internal C++ APIs, but neither fully supports the ability to modify the DAG "
    "during execution. Orleans [14] and Akka [1] are two actor frameworks well suited to "
    "developing highly available systems. However, compared to Auk, they provide less "
    "support for recovery from data loss."
)


def test_a_quote_cut_before_the_authors_qualifier_returns_the_clause_it_drops() -> None:
    fold = "TensorFlow Fold [33] provides some support for dynamic task graphs"
    assert cut_qualifier(fold + ", as well as MXNet through its internal C++ APIs", RELATED) == (
        "but neither fully supports the ability to modify the DAG during execution"
    )
    assert cut_qualifier(fold + ", as well as MXNet through its internal C++ APIs, but", RELATED)
    actors = "two actor frameworks well suited to developing highly available systems."
    assert cut_qualifier(actors, RELATED).startswith("However, compared to Auk")
    assert cut_qualifier(fold, RELATED) == ""
    assert cut_qualifier("neither fully supports the ability to modify the DAG", RELATED) == ""
    assert cut_qualifier("", RELATED) == cut_qualifier(fold, "") == ""


def test_the_default_pick_passes_over_a_case_whose_quote_drops_the_qualifier() -> None:
    scale = Scale(kind="numeric", min=1, max=5, step=1)
    criteria = [Criterion(criterion_id="c", title="Merit", description="", scale=scale)]
    quotes = {
        "p1": "provides some support for dynamic task graphs, as well as MXNet through its "
        "internal C++ APIs",
        "p2": "but neither fully supports the ability to modify the DAG during execution",
    }
    events = []
    for n, (seat, score) in enumerate([("p1", 1), ("p2", 3)]):
        c, s = 2 * n + 1, 2 * n + 2
        events += [
            LedgerEvent(
                run_id="r", seq=c, event_id=f"e{c}", local_id=f"l{c}", kind="claim",
                speaker=seat, text="Prior work already does this.", tags=["reject_case"],
                citations=[Citation(span_id="s:9", quote=quotes[seat], status="verified")],
                created_at=datetime(2026, 1, 1, tzinfo=UTC), verification="verified",
            ),
            LedgerEvent(
                run_id="r", seq=s, event_id=f"e{s}", local_id=f"l{s}", kind="stance",
                speaker=seat, text="", criterion_id="c", value=score,
                created_at=datetime(2026, 1, 1, tzinfo=UTC), verification="not_applicable",
            ),
        ]  # fmt: skip

    def cases(spans: dict[str, str] | None) -> list[AgendaItem]:
        built = build_agenda(reduce(events), criteria, ["p1", "p2"], spans=spans)
        return [i for i in built if i.kind == "reject_case"]

    assert [i.speakers[0] for i in cases(None) if i.selected] == ["p1"]
    cut, whole = cases({"s:9": RELATED})
    assert (cut.selected, whole.selected, whole.qualifier) == (False, True, "")
    assert cut.qualifier.startswith("but neither fully supports") and cut.qualifier in cut.detail
    assert cut.qualifier in _question(cut, None).text


def test_an_untrusted_claim_names_what_failed_a_quote_or_a_number() -> None:
    def claim(n: int, status: Literal["verified", "unverified"], numbers: list[str]) -> LedgerEvent:
        return LedgerEvent(
            run_id="r", seq=n, event_id=f"e{n}", local_id=f"l{n}", kind="claim", speaker="p1",
            text="It runs 31.4x faster.", created_at=datetime(2026, 1, 1, tzinfo=UTC),
            citations=[Citation(span_id="s:1", quote="it runs faster", status=status)],
            verification="partially_verified" if status == "verified" else "unverified",
            ext={"unsupported_numbers": numbers} if numbers else {},
        )  # fmt: skip

    events = [claim(1, "verified", ["31.4x"]), claim(2, "unverified", [])]
    built = build_agenda(reduce(events), [], ["p1"])
    number, quote = (next(i for i in built if i.event_ids == [e]) for e in ("e1", "e2"))
    assert number.title.startswith("Number not in the quote: ")
    assert number.detail.startswith("The claim states 31.4x, which its quoted words do not contain")
    assert quote.title.startswith("Quote failed the check: ")
    assert "does not match the paper" in quote.detail


def test_a_claim_with_one_failed_quote_of_two_shows_the_failed_one() -> None:
    event = LedgerEvent(
        run_id="r", seq=1, event_id="e1", local_id="l1", kind="claim", speaker="p1",
        text="The evaluation is only microbenchmarks.", created_at=datetime(2026, 1, 1, tzinfo=UTC),
        citations=[
            Citation(span_id="s:1", quote="we study the following questions", status="verified"),
            Citation(span_id="s:2", quote="words the paper never wrote", status="unverified"),
        ],
        verification="partially_verified",
    )  # fmt: skip
    (item,) = build_agenda(reduce([event]), [], ["p1"])
    assert (item.span_id, item.quote) == ("s:2", "words the paper never wrote")
    assert item.detail.startswith("One of this claim's 2 quotes does not match the paper")


def test_the_chairs_scope_note_counts_its_items_in_words() -> None:
    assert _scope_note(1)["text"] == "The chair set the debate agenda: 1 item."
    assert _scope_note(3)["text"] == "The chair set the debate agenda: 3 items."


def test_one_point_from_several_seats_is_one_item_and_both_sides_are_tested() -> None:
    """Repetition is not independent evidence: the same concern from two seats is one item
    that keeps both seats, and the default picks test the decisive concern and the
    decisive strength alike."""
    scale = Scale(kind="numeric", min=1, max=5, step=1)
    criteria = [Criterion(criterion_id="c", title="Merit", description="", scale=scale)]
    at = datetime(2026, 1, 1, tzinfo=UTC)

    def claim(n: int, seat: str, text: str, tag: str, quote: str) -> LedgerEvent:
        ext = {"review": {"severity": "major"}} if tag == "weakness" else {}
        return LedgerEvent(
            run_id="r", seq=n, event_id=f"e{n}", local_id=f"l{n}", kind="claim", speaker=seat,
            text=text, tags=[tag], ext=ext, created_at=at, verification="verified",
            citations=[Citation(span_id="s:4", quote=quote, status="verified")],
        )  # fmt: skip

    def stance(n: int, seat: str, value: int, targets: list[str]) -> LedgerEvent:
        return LedgerEvent(
            run_id="r", seq=n, event_id=f"e{n}", local_id=f"l{n}", kind="stance", speaker=seat,
            text="", criterion_id="c", value=value, targets=targets, created_at=at,
            verification="not_applicable",
        )  # fmt: skip

    events = [
        claim(1, "p1", "The stripe count changes with the placement policy.", "weakness", "16"),
        claim(2, "p2", "Placement and stripe count change together, a confound.", "weakness",
              "16"),
        claim(3, "p3", "Throughput rises at every scale in Table 3.", "strength", "169"),
        stance(4, "p1", 2, ["e1"]), stance(5, "p2", 2, ["e2"]), stance(6, "p3", 4, ["e3"]),
    ]  # fmt: skip
    built = build_agenda(reduce(events), criteria, ["p1", "p2", "p3"])
    concerns = [i for i in built if i.kind == "weakness"]
    assert len(concerns) == 1
    assert concerns[0].event_ids == ["e1", "e2"] and concerns[0].speakers == ["p1", "p2"]
    assert concerns[0].ask == ["p3"] and "counts once" in concerns[0].detail
    [strength] = [i for i in built if i.kind == "strength"]
    assert strength.ask == ["p1", "p2"]
    assert {"weakness", "strength"} <= {i.kind for i in built if i.selected}
