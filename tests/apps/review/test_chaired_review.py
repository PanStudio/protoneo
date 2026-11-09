"""A chaired review end to end (D-31): gates hold, a passage-anchored question reaches its
panelist, the second gate returns, and the report still builds from the record."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from apps.review.chair import ALL_GATES, CHAIR_ID
from apps.review.jobs import LaunchRequest, launch
from apps.review.manifest import ReviewApp
from apps.review.orchestrate import finish_run
from protoneo.api.v1.schemas import InterventionRequest
from protoneo.core.spec import Citation
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import KernelContext, build_context
from protoneo.sources.parsers import IngestOptions, parse

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
Responder = Callable[[LLMRequest], dict[str, Any]]


async def _ctx(home: Path, responder: Responder) -> KernelContext:
    return await build_context(
        home, ScriptedLLM(default=responder), manifests=[ReviewApp().manifest()],
        lineup="synthetic", parse_fn=parse,
    )  # fmt: skip


async def _settle(ctx: KernelContext, run_id: str) -> str:
    await ctx.runs.executor.wait(run_id)
    run = await ctx.store.runs.get(run_id)
    assert run is not None
    return run.status


async def _open_gate(ctx: KernelContext, run_id: str) -> Any:
    turns = await ctx.store.turns.list_for_run(run_id)
    gates = [t for t in turns if t.status == "awaiting_human"]
    assert len(gates) == 1 and gates[0].participant_id == CHAIR_ID and gates[0].phase == "gate"
    return gates[0]


async def _continue(ctx: KernelContext, run_id: str) -> str:
    gate = await _open_gate(ctx, run_id)
    await ctx.runs.respond_human(run_id, gate.turn_id, {"output": {"events": []}})
    return await _settle(ctx, run_id)


@pytest.mark.asyncio
async def test_chaired_review_holds_at_gates_and_answers_a_passage(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch, review_responder: Responder
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    ctx = await _ctx(lineup_home, review_responder)
    try:
        source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
        spans = await ctx.sources.spans(source.source_id)
        body = next(s for s in spans if s.kind == "paragraph" and len(s.text.split()) > 12)
        job = await launch(ctx, LaunchRequest(
            source_ids=[source.source_id], program_id="adaptive_venue", role="author",
            chair=True, gates=list(ALL_GATES),
        ))  # fmt: skip
        run_id = job.run_id

        # First gate: the independent assessments are in and nobody has debated.
        assert await _settle(ctx, run_id) == "awaiting_human"
        task = await ctx.runs.human_task(run_id, (await _open_gate(ctx, run_id)).turn_id)
        assert task["label"] and task["kind"] == "moderate" and task["instructions"]
        state = await ctx.runs.state(run_id)
        assert {t.phase for t in state.turns.values()} == {"independent", "gate"}

        # Second gate: the debate ran, and a panelist put a question to the chair.
        assert await _continue(ctx, run_id) == "awaiting_human"
        state = await ctx.runs.state(run_id)
        asked = state.ledger.open_items(CHAIR_ID)
        assert [q.speaker for q in asked] == ["p_skeptic"]
        await ctx.runs.intervene(run_id, InterventionRequest(
            text="Yes, that workload is in scope.", kind="answer", targets=[asked[0].event_id],
        ))  # fmt: skip
        assert not (await ctx.runs.state(run_id)).ledger.open_items(CHAIR_ID)

        # A question from a selected passage goes to a panelist.
        quote = " ".join(body.text.split()[:8])
        event = await ctx.runs.intervene(run_id, InterventionRequest(
            text="Does this passage hold for the larger runs?", kind="question",
            addressed_to=["p_technical"],
            citations=[Citation(span_id=body.span_id, quote=quote)],
        ))  # fmt: skip
        assert event.speaker == CHAIR_ID
        assert event.verification == "verified" and event.citations[0].status == "verified"
        state = await ctx.runs.state(run_id)
        assert event.event_id in [e.event_id for e in state.ledger.open_items("p_technical")]

        # Continuing reopens the debate for that panelist and comes back to the chair.
        assert await _continue(ctx, run_id) == "awaiting_human"
        state = await ctx.runs.state(run_id)
        assert not state.ledger.open_items("p_technical")
        answers = [
            e for e in state.ledger.events if e.kind == "answer" and event.event_id in e.targets
        ]
        assert [a.speaker for a in answers] == ["p_technical"]

        # Now the synthesis may start and the run finishes.
        assert await _continue(ctx, run_id) == "completed"
        turns = await ctx.store.turns.list_for_run(run_id)
        assert [t.phase for t in turns].count("gate") == 3
        run = await ctx.store.runs.get(run_id)
        assert run is not None
        assert "Chaired by a human" in str(run.spec["meta"]["provenance_notes"])

        # After the run, a question on a passage goes through the interview, passage attached.
        answer = await ctx.interviews.interview(
            run_id, "p_technical", "What does this passage imply?",
            passages=[Citation(span_id=body.span_id, quote=quote)],
        )  # fmt: skip
        record = await ctx.runs.state(run_id)
        question = record.ledger.event(answer.question_event_id)
        assert question.verification == "verified" and question.citations[0].span_id == body.span_id
        assert record.ledger.event(answer.events[0].event_id).ext["probe"]

        # The seat changes nothing downstream: the report builds from the record.
        result = await finish_run(ctx, run_id)
        assert [status for _, status in result.reports.values()] == ["completed"]
        grid = (await ctx.runs.record(run_id)).spec.participants
        assert grid[-1].participant_id == CHAIR_ID
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_an_unverifiable_passage_is_flagged_not_hidden(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch, review_responder: Responder
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    ctx = await _ctx(lineup_home, review_responder)
    try:
        source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
        span = (await ctx.sources.spans(source.source_id))[3]
        job = await launch(ctx, LaunchRequest(
            source_ids=[source.source_id], program_id="adaptive_venue", role="author",
            chair=True, gates=["assessments"],
        ))  # fmt: skip
        assert await _settle(ctx, job.run_id) == "awaiting_human"
        event = await ctx.runs.intervene(job.run_id, InterventionRequest(
            text="Note on this.", kind="note",
            citations=[Citation(span_id=span.span_id, quote="words that appear nowhere in it")],
        ))  # fmt: skip
        assert event.verification == "unverified"
    finally:
        await ctx.close()


def test_launch_rejects_a_chaired_ensemble_and_gates_without_a_chair() -> None:
    with pytest.raises(ValueError, match="ensemble"):
        LaunchRequest(source_ids=["s"], program_id="p", chair=True, panels=2)
    with pytest.raises(ValueError, match="need chair"):
        LaunchRequest(source_ids=["s"], program_id="p", gates=["cruxes"])


@pytest.mark.asyncio
async def test_a_chair_can_scope_the_debate_to_their_own_items(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch, review_responder: Responder
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    ctx = await _ctx(lineup_home, review_responder)
    try:
        source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
        job = await launch(ctx, LaunchRequest(
            source_ids=[source.source_id], program_id="adaptive_venue", role="author",
            chair=True, gates=["assessments"],
        ))  # fmt: skip
        run_id = job.run_id
        assert await _settle(ctx, run_id) == "awaiting_human"
        event = await ctx.runs.intervene(run_id, InterventionRequest(
            text="Is the workload representative?", kind="question", addressed_to=["p_technical"],
        ))  # fmt: skip
        gate = await _open_gate(ctx, run_id)
        scope = {
            "local_id": "n1", "kind": "note", "targets": [], "addressed_to": [],
            "criterion_id": None, "text": "Argue only this.", "value": None, "confidence": None,
            "citations": [], "tags": ["chair_scope"], "ext": {"outcome": None, "agenda": None},
        }  # fmt: skip
        await ctx.runs.respond_human(run_id, gate.turn_id, {"output": {"events": [scope]}})
        assert await _settle(ctx, run_id) == "completed"
        turns = await ctx.store.turns.list_for_run(run_id)
        debate = {t.participant_id for t in turns if t.phase == "debate"}
        assert debate == {"p_technical"}, debate
        state = await ctx.runs.state(run_id)
        assert any(e.kind == "answer" and event.event_id in e.targets for e in state.ledger.events)
    finally:
        await ctx.close()
