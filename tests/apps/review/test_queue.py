"""The program queue's invariants: every stage transition, idempotent scans, one panel at a
time, and a restart that carries on with what was queued."""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

import pytest

from apps.review.manifest import ReviewApp
from apps.review.programs import FormField, ReviewForm, load_program
from apps.review.queue.items import _your_scores, queue_overview, queue_view
from apps.review.queue.packets import PacketStore, packets_root
from apps.review.queue.scheduler import STATE_KEY, QueueScheduler
from apps.review.queue.stages import PaperFacts, needs_you, next_action, stage_of
from protoneo.llm.testing import ScriptedLLM
from protoneo.runtime.context import KernelContext, build_context
from protoneo.sources.parsers import ParseRequest, parse
from tests.apps.review.conftest import review_respond

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
FORM = Path(__file__).parents[2] / "fixtures" / "forms" / "linklings_synthetic.txt"
PROGRAM = "adaptive_venue"

_READY = {"source_status": "ready", "analysis_status": "done", "compliance_done": True}
_JOB = {**_READY, "job_id": "j1"}
PAPER = "/review/submissions/s1"
JOB = "/review/jobs/j1"


@pytest.mark.parametrize(
    ("facts", "stage", "kind", "href"),
    [
        ({"source_status": "parsing"}, "preparing", "open_paper", PAPER),
        ({"source_status": "pending"}, "preparing", "open_paper", PAPER),
        ({"source_status": "ready"}, "preparing", "open_paper", PAPER),
        ({"source_status": "ready", "analysis_status": "waiting"},
         "preparing", "open_paper", PAPER),
        ({"source_status": "ready", "analysis_status": "running"},
         "preparing", "open_paper", PAPER),
        ({"source_status": "ready", "analysis_status": "done"}, "preparing", "open_paper", PAPER),
        ({"source_status": "failed", "source_error": "bad"}, "failed", "retry", None),
        ({"source_status": "ready", "analysis_status": "failed"}, "failed", "retry", None),
        (_READY, "ready", "start", None),
        ({**_JOB, "run_status": "created"}, "queued", "open_paper", PAPER),
        ({**_JOB, "run_status": "queued"}, "panel", "open_paper", JOB),
        ({**_JOB, "run_status": "running"}, "panel", "open_paper", JOB),
        ({**_JOB, "run_status": "paused"}, "panel", "open_paper", JOB),
        (
            {**_JOB, "run_status": "awaiting_human", "gate_open": True},
            "agenda", "open_agenda", f"{JOB}?tab=agenda",
        ),
        (
            {**_JOB, "run_status": "running", "gate_open": True},
            "agenda", "open_agenda", f"{JOB}?tab=agenda",
        ),
        ({**_JOB, "run_status": "awaiting_human"}, "panel", "open_paper", JOB),
        ({**_JOB, "run_status": "running", "gate_answered": True}, "debate", "open_paper", JOB),
        ({**_JOB, "run_status": "paused", "gate_answered": True}, "debate", "open_paper", JOB),
        (
            {**_JOB, "run_status": "completed", "report_status": "building"},
            "drafting", "open_paper", JOB,
        ),
        ({**_JOB, "run_status": "completed"}, "drafting", "open_paper", JOB),
        (
            {**_JOB, "run_status": "completed", "report_status": "done"},
            "your_review", "open_review", f"{JOB}?tab=review",
        ),
        (
            {**_JOB, "run_status": "completed", "report_status": "done",
             "worksheet_status": "draft"},
            "your_review", "open_review", f"{JOB}?tab=review",
        ),
        (
            {**_JOB, "run_status": "completed", "report_status": "done",
             "worksheet_status": "exported"},
            "exported", "download", f"{JOB}?tab=review",
        ),
        ({**_JOB, "run_status": "failed", "run_error": "x"}, "failed", "retry", None),
        ({**_JOB, "run_status": "cancelled"}, "failed", "retry", None),
        ({**_JOB, "run_status": None}, "failed", "retry", None),
        (
            {**_JOB, "run_status": "completed", "report_status": "failed"},
            "failed", "retry", None,
        ),
    ],
)  # fmt: skip
def test_stage_and_action(
    facts: dict[str, object], stage: str, kind: str, href: str | None
) -> None:
    derived = PaperFacts(**facts)  # type: ignore[arg-type]
    assert stage_of(derived) == stage
    action = next_action(stage_of(derived), derived, "s1")
    assert (action.kind, action.href) == (kind, href)
    assert needs_you(stage_of(derived)) == (stage in ("agenda", "your_review"))


def test_your_scores_read_only_the_humans_form_ratings() -> None:
    rating = FormField(
        field_id="overall_merit", question="Overall Merit", kind="choice", required=True,
        options=["1. REJECT", "3. ACCEPT"], source="criterion", ref="overall_merit", values=[1, 3],
    )  # fmt: skip
    text = FormField(
        field_id="strengths", question="Strengths", kind="text", required=True,
        source="section", ref="strengths",
    )  # fmt: skip
    program = load_program("adaptive_venue").model_copy(
        update={"review_form": ReviewForm(format="linklings", fields=[rating, text])}
    )
    states = {"overall_merit": {"value": "3. ACCEPT", "origin": "you"},
              "strengths": {"value": "Clear design.", "origin": "panel"}}  # fmt: skip
    row = {"fields": json.dumps({"states": states})}
    assert [(s.criterion_id, s.value) for s in _your_scores(row, program)] == [("overall_merit", 3)]
    assert _your_scores(None, program) == []
    assert _your_scores({"fields": json.dumps({"states": {}})}, program) == []


def _parse_markdown(request: ParseRequest) -> object:
    """Every packet PDF parses as the synthetic paper, with no Docling and no worker process."""
    text = FIXTURE.read_text(encoding="utf-8")
    return parse(ParseRequest(fmt="markdown", filename="p.md", options=request.options, text=text))


async def _kernel(home: Path, review: ReviewApp) -> KernelContext:
    ctx = await build_context(
        home, ScriptedLLM(default=review_respond), manifests=[review.manifest()],
        lineup="synthetic", parse_fn=_parse_markdown,  # type: ignore[arg-type]
    )  # fmt: skip
    ctx.app_state[STATE_KEY] = QueueScheduler(ctx, review.worker(ctx), poll_s=0.01)
    return ctx


def _packet(home: Path, key: str, *, form: bool = True) -> None:
    folder = packets_root_for(home) / key
    folder.mkdir(parents=True)
    (folder / f"{key}.pdf").write_bytes(FIXTURE.read_bytes() + key.encode())
    (folder / "README.pdf").write_bytes(b"ignored")
    if form:
        shutil.copy(FORM, folder / f"{key}_review.txt")


def packets_root_for(home: Path) -> Path:
    return home / "inputs" / PROGRAM / "packets"


async def _until(check, timeout: float = 30.0) -> None:  # type: ignore[no-untyped-def]
    deadline = asyncio.get_running_loop().time() + timeout
    while not await check():
        assert asyncio.get_running_loop().time() < deadline, "timed out"
        await asyncio.sleep(0.02)


def _scheduler(ctx: KernelContext) -> QueueScheduler:
    scheduler = ctx.app_state[STATE_KEY]
    assert isinstance(scheduler, QueueScheduler)
    return scheduler


async def _rows(ctx: KernelContext) -> list[tuple[str, str, str | None]]:
    """(submission, run, status) of every packet job."""
    rows = await ctx.store.app("review").fetchall(
        "SELECT j.submission_id, j.run_id FROM app_review_jobs j "
        "JOIN app_review_packets p ON p.submission_id = j.submission_id ORDER BY j.created_at"
    )
    out = []
    for r in rows:
        run = await ctx.store.runs.get(r["run_id"])
        assert run is not None
        out.append((r["submission_id"], r["run_id"], run.status))
    return out


async def _gates_held_in_order(ctx: KernelContext, n: int) -> None:
    """All ``n`` runs waiting at the gate, each started only after the one before reached it."""
    await _until(lambda: _all_at_gate(ctx, n))
    runs = await _rows(ctx)
    held = []
    for _, run_id, _status in runs:
        gate = next(
            t for t in await ctx.store.turns.list_for_run(run_id) if t.phase == "gate"
        )
        run = await ctx.store.runs.get(run_id)
        assert run is not None and run.started_at is not None
        held.append((run.started_at, gate.created_at))
    for (_, gated), (started, _) in zip(held, held[1:], strict=False):
        assert gated <= started


async def _all_at_gate(ctx: KernelContext, n: int) -> bool:
    rows = await _rows(ctx)
    return len(rows) == n and all(s == "awaiting_human" for _, _, s in rows)


async def _ready(ctx: KernelContext, n: int) -> None:
    async def check() -> bool:
        worker = ctx.app_state["review"]
        view = await queue_view(ctx, worker, PROGRAM)
        return len(view.items) == n and all(i.stage == "ready" for i in view.items)

    await _until(check)


@pytest.mark.asyncio
async def test_scan_is_idempotent_and_reports_unreadable_packets(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    _packet(lineup_home, "pap2")
    _packet(lineup_home, "pap10")
    _packet(lineup_home, "nope", form=False)
    review = ReviewApp()
    ctx = await _kernel(lineup_home, review)
    try:
        first = await _scheduler(ctx).scan(PROGRAM)
        second = await _scheduler(ctx).scan(PROGRAM)
        packets = await PacketStore(ctx).for_program(PROGRAM)
        worker = ctx.app_state["review"]
        view = await queue_view(ctx, worker, PROGRAM)
        overview = await queue_overview(ctx, worker)
    finally:
        await ctx.close()
    # The overview carries each program's rows, so Papers needs no view per program.
    # Stages move under the live worker between the two reads; the rows do not.
    rows = [[(i.submission_id, i.packet_key) for i in p.items] for p in overview.programs]
    assert rows == [[(i.submission_id, i.packet_key) for i in view.items]]
    assert len(view.items) == 2
    assert first.added == ["pap2", "pap10"]
    assert [s.packet_key for s in first.skipped] == ["nope"]
    assert second.added == [] and second.existing == ["pap2", "pap10"]
    assert [p.packet_key for p in packets] == ["pap2", "pap10"]
    assert all("<<NEW REVIEW>>" in p.form_text for p in packets)


@pytest.mark.asyncio
async def test_panels_run_one_at_a_time_and_a_job_is_not_started_twice(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    for key in ("a1", "a2", "a3"):
        _packet(lineup_home, key)
    review = ReviewApp()
    ctx = await _kernel(lineup_home, review)
    try:
        scheduler = _scheduler(ctx)
        await scheduler.scan(PROGRAM)
        await _ready(ctx, 3)
        ids = [p.submission_id for p in await PacketStore(ctx).for_program(PROGRAM)]
        first = await scheduler.enqueue(PROGRAM, ids)
        again = await scheduler.enqueue(PROGRAM, ids)
        await _gates_held_in_order(ctx, 3)
        jobs = await _rows(ctx)
    finally:
        await ctx.close()
    assert first.queued == ids
    assert again.queued == [] and all(s.reason == "already has a job" for s in again.skipped)
    assert len(jobs) == 3


@pytest.mark.asyncio
async def test_a_restart_starts_what_was_queued_and_not_yet_started(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    for key in ("r1", "r2", "r3"):
        _packet(lineup_home, key)
    review = ReviewApp()
    ctx = await _kernel(lineup_home, review)
    try:
        scheduler = _scheduler(ctx)
        await scheduler.scan(PROGRAM)
        await _ready(ctx, 3)
        ids = [p.submission_id for p in await PacketStore(ctx).for_program(PROGRAM)]
        await scheduler.enqueue(PROGRAM, ids)
        # The scheduler task has not run yet: this is a server that died with all three queued.
        await scheduler.close()
        assert {s for _, _, s in await _rows(ctx)} == {"created"}
    finally:
        await ctx.close()

    review = ReviewApp()
    ctx = await _kernel(lineup_home, review)
    try:
        await review.startup(ctx)
        await ctx.runs.recover()
        await _gates_held_in_order(ctx, 3)
        assert await _scheduler(ctx).start() == []
        assert packets_root(ctx, PROGRAM).is_dir()
    finally:
        await review.shutdown(ctx)
        await ctx.close()
