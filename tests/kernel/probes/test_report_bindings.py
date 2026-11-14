"""Report builder: bindings from the record (I-10), protected edits, section events (§10.2)."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from protoneo.core.clock import now_iso
from protoneo.core.scale import Scale
from protoneo.core.spec import Criterion, ParticipantSpec, ProtocolSpec, RunSpec, Span
from protoneo.llm.gateway import LLMRequest
from protoneo.llm.testing import Rule, ScriptedLLM
from protoneo.probes.report import ReportBuilder
from protoneo.probes.report_types import FieldBinding, ReportTemplate, SectionSpec
from protoneo.probes.report_writer import NO_NUMBERS_RULE, section_tokens
from protoneo.sources.parsers import parse
from protoneo.sources.segment import row_to_span
from protoneo.sources.service import SourceService
from protoneo.store import EventRow, LedgerRow, RunRow, Store
from protoneo.tools.registry import default_tool_registry

RUN = "run_rep"
DOC = "# Intro\n\nThe cache stores checkpoints every ten minutes.\n\n## Method\n\nWe run.\n"
QUOTE = "stores checkpoints every ten minutes"
FIVE = Scale(kind="ordinal", min=1, max=5, step=1, labels=["poor", "weak", "fair", "good", "top"])
YES_NO = Scale(kind="boolean", labels=["No (no measurements)", "Yes (reports measurements)"])


def ai(pid: str, role: str, caps: set[str]) -> ParticipantSpec:
    return ParticipantSpec.model_validate(
        {
            "participant_id": pid,
            "kind": "ai",
            "role": role,
            "model": f"m-{pid}",
            "capabilities": caps,
        }  # fmt: skip
    )


TEMPLATE = ReportTemplate(
    template_id="summary_v1",
    audience="owner",
    title="Run summary",
    sections=[
        SectionSpec(
            section_id="summary",
            title="Summary",
            instructions="Summarize.",
            include=["decisions", "claims:tag=weakness", "cruxes"],
        ),  # fmt: skip
        SectionSpec(section_id="details", title="Details", instructions="Detail the method."),
    ],
    bindings=[
        FieldBinding(field="decisions.overall", source="decision", ref="overall"),
        FieldBinding(field="decisions.artifact", source="decision", ref="artifact"),
        FieldBinding(field="distributions.overall", source="distribution", ref="overall"),
        FieldBinding(field="distributions.artifact", source="distribution", ref="artifact"),
        FieldBinding(field="metrics.changes", source="metric", ref="total_changes"),
        FieldBinding(field="weaknesses", source="event_list", ref="claims:tag=weakness"),
    ],
    writer=ai("writer", "Writer", {"write"}),
)


@dataclass
class Env:
    store: Store
    spans: list[Span]
    builder: ReportBuilder
    llm: ScriptedLLM


def writer_reply(spans: list[Span]) -> dict[str, Any]:
    span = next(s for s in spans if QUOTE in s.text)
    return {
        "body_md": "Overall 5/5, a clear accept. The cache checkpoints often.",
        "citations": [
            {"span": f"s:{span.seq}", "event": None, "quote": QUOTE},
            {"span": f"s:{span.seq}", "event": None, "quote": "the cache never fails at all"},
            {"span": None, "event": "e1", "quote": ""},
        ],
    }


BATCH = "Write the report sections below"
"""Text only the turn that writes several sections carries."""


def writer_replies(spans: list[Span]) -> Any:
    """The scripted writer: one section's answer, or one per section the turn asks for."""

    def reply(req: LLMRequest) -> dict[str, Any]:
        ids = re.findall(r'^Section "([^"]+)", titled', req.messages[-1].content, re.M)
        if not ids:
            return writer_reply(spans)
        return {"sections": {sid: writer_reply(spans) for sid in ids}}

    return reply


async def seed_run(store: Store, source_id: str) -> None:
    spec = RunSpec(
        app="test_app", sources=[source_id],
        criteria=[Criterion(criterion_id="overall", title="Overall", scale=FIVE),
                  Criterion(criterion_id="artifact", title="Artifact", scale=YES_NO)],
        participants=[ai("a", "Technical", {"assess"}), ai("b", "Skeptic", {"assess"})],
        protocol=ProtocolSpec(name="independent"), policy="generic",
    )  # fmt: skip
    cite = [{"span_id": "x", "event_id": None, "quote": "q", "status": "verified"}]
    rows = [
        LedgerRow(
            speaker="a",
            kind="claim",
            text="Checkpoints are too rare.",
            tags=["weakness"],
            citations=cite,
            verification="verified",
        ),  # fmt: skip
        LedgerRow(
            speaker="a",
            kind="stance",
            criterion_id="overall",
            value=2,
            targets=["e1"],
            verification="not_applicable",
        ),  # fmt: skip
        LedgerRow(
            speaker="b",
            kind="stance",
            criterion_id="overall",
            value=3,
            verification="not_applicable",
        ),  # fmt: skip
        LedgerRow(
            speaker="system",
            kind="decision",
            criterion_id="overall",
            value=2,
            targets=["e2", "e3"],
            verification="not_applicable",
            ext={"method": "median", "distribution": {"a": 2, "b": 3}},
        ),  # fmt: skip
        LedgerRow(
            speaker="system",
            kind="decision",
            criterion_id="artifact",
            value=True,
            verification="not_applicable",
            ext={"method": "majority", "distribution": {"a": True, "b": False}},
        ),  # fmt: skip
    ]
    run = RunRow(run_id=RUN, app="test_app", spec=spec.model_dump(mode="json"),
                 spec_hash=spec.spec_hash(), status="completed", created_at=now_iso())  # fmt: skip
    async with store.tx() as tx:
        await store.runs.insert(tx, run)
        await store.ledger.append(tx, RUN, rows)


@pytest.fixture
async def env(tmp_path: Path) -> AsyncIterator[Env]:
    store = await Store.open(tmp_path / "data" / "protoneo.db")
    try:
        src = await SourceService(store, parse_fn=parse).ingest_text(DOC, title="doc")
        spans = [row_to_span(r) for r in await store.spans.list(src.source_id)]
        await seed_run(store, src.source_id)
        llm = ScriptedLLM(default=writer_replies(spans))
        yield Env(store, spans, ReportBuilder(store, llm, default_tool_registry()), llm)
    finally:
        await store.close()


async def test_structured_fields_come_from_the_ledger_not_the_writer(env: Env) -> None:
    report = await env.builder.build(RUN, TEMPLATE, spans=env.spans)

    decision = report.structured["decisions"]["overall"]
    assert decision["value"] == 2 and decision["label"] == "weak"
    assert decision["method"] == "median" and decision["event_id"] == "e4"
    assert report.structured["distributions"]["overall"] == {"a": 2, "b": 3}
    assert report.structured["metrics"]["changes"] == 0
    assert [w["event_id"] for w in report.structured["weaknesses"]] == ["e1"]
    assert set(report.structured) == {"decisions", "distributions", "metrics", "weaknesses"}

    summary = report.section("summary")
    assert summary is not None and "5/5" in summary.body_md
    assert [c.status for c in summary.citations] == ["verified", "unverified", "verified"]
    assert summary.verification == "partially_verified"
    assert "| Overall | 2 (weak) | median | Technical: 2, Skeptic: 3 |" in report.body
    assert report.structured["decisions"]["artifact"]["label"] == "Yes (reports measurements)"
    assert (
        "| Artifact | Yes (reports measurements) | majority "
        "| Technical: Yes (reports measurements), Skeptic: No (no measurements) |"
    ) in report.body
    assert "5/5" not in report.body.split("## Summary")[0]
    assert "**Unverified citations**" in report.body and "the cache never fails" in report.body
    assert "Machine-generated and advisory." in report.body

    prompt = next(m.content for m in env.llm.calls[0].messages if m.role == "user")
    assert NO_NUMBERS_RULE in prompt and "Checkpoints are too rare." in prompt
    assert await env.store.ledger.max_seq(RUN) == 5
    turns = await env.store.turns.list_for_run(RUN)
    assert {(t.phase, t.kind, t.status, t.step_index) for t in turns} == {
        ("report", "write", "accepted", None)
    }


async def test_edited_fields_survive_regeneration(env: Env) -> None:
    await env.builder.build(RUN, TEMPLATE, spans=env.spans)
    edited = await env.builder.edit(
        RUN, "summary_v1", structured_updates={"decisions.overall.value": 3},
        section_updates={"summary": "Written by the chair."}, edited_by="human:chair",
    )  # fmt: skip
    assert edited.protected_fields == ["decisions.overall.value", "sections.summary"]
    calls_before = len(env.llm.calls)

    rebuilt = await env.builder.build(RUN, TEMPLATE, spans=env.spans)

    assert edited.structured["decisions"]["overall"]["label"] == "fair"
    assert rebuilt.structured["decisions"]["overall"]["value"] == 3
    assert rebuilt.structured["decisions"]["overall"]["method"] == "median"
    summary = rebuilt.section("summary")
    assert summary is not None and summary.body_md == "Written by the chair."
    assert summary.status == "edited"
    assert len(env.llm.calls) - calls_before == 1  # only the unprotected section is rewritten
    assert "| Overall | 3 (fair) (edited by a person) |" in rebuilt.body
    assert rebuilt.protected_fields == edited.protected_fields
    revisions = await env.store.reports.revisions(RUN, "summary_v1")
    assert [r.status for r in revisions][-1] == "completed" and revisions[-1].revision > 4


async def test_section_events_and_failed_sections(env: Env) -> None:
    env.llm.add(Rule(contains=BATCH, content="not json"))
    env.llm.add(Rule(contains='report section "Details"', content="not json"))
    seen: list[EventRow] = []

    report = await env.builder.build(RUN, TEMPLATE, spans=env.spans, on_event=seen.append)

    events = await env.store.events.read_after(RUN)
    assert [e.type for e in events] == [
        "report_section_done", "report_section_done", "report_completed"
    ]  # fmt: skip
    assert [e.seq for e in seen] == [e.seq for e in events]
    assert [e.data["section_id"] for e in events[:2]] == ["summary", "details"]
    assert [e.data["status"] for e in events[:2]] == ["done", "failed"]
    assert events[2].data["failed"] == ["details"] and report.status == "partial"
    details = report.section("details")
    assert details is not None and details.status == "failed"
    assert "could not be written" in details.body_md and "could not be written" in report.body
    assert [r.status for r in await env.store.reports.revisions(RUN, "summary_v1")] == [
        "building", "building", "partial"
    ]  # fmt: skip
    turns = await env.store.turns.list_for_run(RUN)
    assert sorted(t.status for t in turns) == ["accepted", "failed", "failed"]


async def test_placeholder_text_is_sent_back_to_the_writer(env: Env) -> None:
    draft = writer_reply(env.spans) | {"body_md": "The cache is xxx faster (TBD)."}
    both = {"sections": {"summary": writer_reply(env.spans), "details": draft}}
    env.llm.add(Rule(contains=BATCH, content=both, times=1))

    report = await env.builder.build(RUN, TEMPLATE, spans=env.spans)

    details = report.section("details")
    assert details is not None and details.status == "done" and "xxx" not in details.body_md
    prompts = ["\n".join(m.content for m in r.messages) for r in env.llm.calls]
    retries = [p for p in prompts if "sections.details.body_md holds placeholder text" in p]
    assert len(retries) == 1 and "['xxx', 'TBD']" in retries[0]


async def test_a_panel_label_in_a_section_is_sent_back_for_the_role(env: Env) -> None:
    draft = writer_reply(env.spans) | {"body_md": "Panelist B and Panelists C, D disagree."}
    both = {"sections": {"summary": writer_reply(env.spans), "details": draft}}
    env.llm.add(Rule(contains=BATCH, content=both, times=1))

    report = await env.builder.build(RUN, TEMPLATE, spans=env.spans)

    details = report.section("details")
    assert details is not None and details.status == "done"
    assert "Panelist" not in details.body_md
    prompts = ["\n".join(m.content for m in r.messages) for r in env.llm.calls]
    retries = [p for p in prompts if "sections.details.body_md names" in p]
    assert len(retries) == 1 and "['Panelist B', 'Panelists C']" in retries[0]


async def test_one_turn_writes_every_section_and_they_commit_in_order(env: Env) -> None:
    report = await env.builder.build(RUN, TEMPLATE, spans=env.spans)

    assert len(env.llm.calls) == 1
    prompt = next(m.content for m in env.llm.calls[0].messages if m.role == "user")
    assert prompt.count("Checkpoints are too rare.") == 2  # once in the record, once in the ledger
    assert 'Section "summary", titled "Summary"' in prompt
    assert 'Section "details", titled "Details"' in prompt
    assert [s.section_id for s in report.sections] == ["summary", "details"]
    assert all(s.status == "done" and s.turn_id == report.sections[0].turn_id
               for s in report.sections)  # fmt: skip
    events = await env.store.events.read_after(RUN)
    assert [e.data.get("section_id") for e in events[:2]] == ["summary", "details"]
    turns = await env.store.turns.list_for_run(RUN)
    assert [(t.status, t.turn_id) for t in turns] == [("accepted", report.sections[0].turn_id)]


def test_streamed_text_goes_to_the_section_being_written() -> None:
    seen: list[tuple[str, str]] = []
    forward = section_tokens(["summary", "details"], lambda sid, text: seen.append((sid, text)))
    assert forward is not None
    for delta in ['{"sections": {"sum', 'mary": {"body_md": "A"', '}, "det', 'ails": {"b', '"}}}']:
        forward(delta)

    assert [sid for sid, _ in seen] == ["summary", "summary", "summary", "details", "details"]


async def test_a_failed_combined_turn_falls_back_to_one_turn_per_section(env: Env) -> None:
    import asyncio

    env.llm.add(Rule(contains=BATCH, content="not json"))
    generate = env.llm.generate
    active = peak = 0

    async def overlapping(*args: Any, **kwargs: Any) -> Any:
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        try:
            await asyncio.sleep(0.01)
            return await generate(*args, **kwargs)
        finally:
            active -= 1

    env.llm.generate = overlapping  # type: ignore[method-assign]

    report = await env.builder.build(RUN, TEMPLATE, spans=env.spans)

    assert peak == 2  # the sections are written at once
    assert report.status == "completed"
    assert [s.section_id for s in report.sections] == ["summary", "details"]
    events = await env.store.events.read_after(RUN)
    assert [e.data.get("section_id") for e in events[:2]] == ["summary", "details"]


async def test_cancelled_build_persists_terminal_state(env: Env) -> None:
    import asyncio

    from protoneo.probes.report import INTERRUPTED

    def cancel_after_section(event: EventRow) -> None:
        raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        await env.builder.build(RUN, TEMPLATE, spans=env.spans, on_event=cancel_after_section)
    reports = await env.builder.latest_for_run(RUN)
    assert len(reports) == 1
    assert reports[0].status == "failed"
    assert reports[0].error == INTERRUPTED
    assert await env.store.reports.latest_with_status("building") == []


async def test_rebuild_after_partial_rewrites_only_failed_sections(env: Env) -> None:
    broken = [
        Rule(contains=BATCH, content="not json"),
        Rule(contains='report section "Details"', content="not json"),
    ]
    env.llm.rules.extend(broken)
    partial = await env.builder.build(RUN, TEMPLATE, spans=env.spans)
    assert partial.status == "partial"
    for rule in broken:
        env.llm.rules.remove(rule)
    calls_before = len(env.llm.calls)

    rebuilt = await env.builder.build(RUN, TEMPLATE, spans=env.spans)

    assert rebuilt.status == "completed"
    assert len(env.llm.calls) - calls_before == 1  # the summary is kept, not written again
    kept, before = rebuilt.section("summary"), partial.section("summary")
    assert kept is not None and before is not None and kept.body_md == before.body_md
    details = rebuilt.section("details")
    assert details is not None and details.status == "done"

    again = await env.builder.build(RUN, TEMPLATE, spans=env.spans)
    assert again.status == "completed"
    assert len(env.llm.calls) - calls_before == 2  # a completed report rebuilds in full
