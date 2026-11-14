"""Launching a review through the API: the P-04 gate, the run, and the author report.

The report is built by the app's listener when the run completes, and a
completed run whose report never got built (a server killed in between)
gets one when the worker starts.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

import apps.review.api.jobs as jobs_api
from apps.review.jobs import LaunchRequest, launch
from apps.review.manifest import ReviewApp
from apps.review.programs import builtin_program_ids
from apps.review.report_worker import ReportWorker
from apps.review.reports.author_report import AUTHOR_REPORT
from protoneo.api.factory import create_app
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import KernelContext, build_context
from protoneo.sources.parsers import IngestOptions, parse

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
PREFIX = "/api/v1/apps/review"
Responder = Callable[[LLMRequest], dict[str, Any]]


async def _context(home: Path, responder: Responder, review: ReviewApp) -> KernelContext:
    return await build_context(
        home, ScriptedLLM(default=responder), manifests=[review.manifest()],
        lineup="synthetic", parse_fn=parse,
    )  # fmt: skip


async def _finish(ctx: KernelContext, run_id: str) -> str:
    for _ in range(10):
        await ctx.runs.executor.wait(run_id)
        run = await ctx.store.runs.get(run_id)
        assert run is not None
        if run.status in ("completed", "failed", "cancelled"):
            return run.status
    raise AssertionError(f"run {run_id} did not stop")


@pytest.mark.asyncio
async def test_launch_gate_run_and_report(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch, review_responder: Responder
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    review = ReviewApp()
    ctx = await _context(lineup_home, review_responder, review)
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:  # fmt: skip
                source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
                body = {"source_ids": [source.source_id], "program_id": "adaptive_venue",
                        "role": "reviewer", "seed": 3}  # fmt: skip
                made = await client.post(f"{PREFIX}/jobs", json=body)
                assert made.status_code == 201, made.text
                job = made.json()

                assert await _finish(ctx, job["run_id"]) == "completed"
                await review.worker(ctx).idle()
                got = (await client.get(f"{PREFIX}/jobs/{job['job_id']}")).json()
                built: list[str] = []
                template_for = jobs_api.template_for

                def counted(template_id: str, *args: Any) -> Any:
                    built.append(template_id)
                    return template_for(template_id, *args)

                with monkeypatch.context() as patched:
                    patched.setattr(jobs_api, "template_for", counted)
                    listed = (await client.get(f"{PREFIX}/jobs")).json()
                overview = (await client.get(f"{PREFIX}/queue/overview")).json()
    finally:
        await ctx.close()

    # A list builds each of a program's report templates once.
    assert built and len(built) == len(set(built))
    # Papers reads its rows and the jobs in one request.
    assert overview["jobs"] == listed
    assert got["status"] == "completed", got
    assert got["report"]["status"] == "completed"
    # Decisions are copied from the report in the program's criterion order.
    decided = [d["criterion_id"] for d in got["decisions"]]
    assert decided == ["overall_merit", "soundness", "novelty", "presentation"]
    assert all(d["value"] is not None for d in got["decisions"])
    assert [j["job_id"] for j in listed] == [job["job_id"]]
    events = [e.type for e in await _events(lineup_home, review_responder, job["run_id"])]
    assert events.index("run_completed") < events.index("report_completed")


async def _events(home: Path, responder: Responder, run_id: str) -> list[Any]:
    ctx = await _context(home, responder, ReviewApp())
    try:
        return await ctx.store.events.read_after(run_id)
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_startup_builds_missing_reports(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch, review_responder: Responder
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    ctx = await _context(lineup_home, review_responder, ReviewApp())
    try:
        source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
        request = LaunchRequest(source_ids=[source.source_id], program_id="adaptive_venue", seed=1)
        job = await launch(ctx, request)
        assert await _finish(ctx, job.run_id) == "completed"
        assert await ctx.reports.latest(job.run_id, AUTHOR_REPORT) is None

        worker = ReportWorker(ctx)
        assert await worker.start() == [job.run_id]
        await worker.idle()
        await worker.close()
        report = await ctx.reports.latest(job.run_id, AUTHOR_REPORT)
        assert report is not None and report.status == "completed"
        assert await ReportWorker(ctx).start() == []
    finally:
        await ctx.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("program_id", builtin_program_ids())
async def test_every_builtin_program_runs(
    program_id: str,
    lineup_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    review_responder: Responder,
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    ctx = await _context(lineup_home, review_responder, ReviewApp())
    try:
        source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
        job = await launch(ctx, LaunchRequest(source_ids=[source.source_id], program_id=program_id))
        status = await _finish(ctx, job.run_id)
        record = await ctx.runs.record(job.run_id)
    finally:
        await ctx.close()
    assert status == "completed", record.run.error or record.run.stop_reason
    assert list(record.decisions) == [c.criterion_id for c in record.spec.criteria]
    assert all(ev.value is not None for ev in record.decisions.values())
    chair = [c.criterion_id for c in record.spec.criteria if c.decision_rule == "chair"]
    assert all(record.decisions[c].ext.get("method") == "chair" for c in chair)


@pytest.mark.asyncio
async def test_job_builds_its_role_report_and_another_on_request(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch, review_responder: Responder
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    review = ReviewApp()
    ctx = await _context(lineup_home, review_responder, review)
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:  # fmt: skip
                both = (await client.get(f"{PREFIX}/programs/self_check")).json()
                both |= {"program_id": "both", "source": "custom",
                         "reports": ["author_report", "reviewer_report"]}  # fmt: skip
                assert (await client.post(f"{PREFIX}/programs", json=both)).status_code == 201
                source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
                body = {"source_ids": [source.source_id], "program_id": "both", "role": "reviewer"}
                job = (await client.post(f"{PREFIX}/jobs", json=body)).json()
                assert await _finish(ctx, job["run_id"]) == "completed"
                await review.worker(ctx).idle()
                got = (await client.get(f"{PREFIX}/jobs/{job['job_id']}")).json()
                url = f"{PREFIX}/jobs/{job['job_id']}/report"
                wrong = await client.post(url, json={"template_id": "pc_report"})
                more = await client.post(url, json={"template_id": "author_report"})
                await review.worker(ctx).idle()
                after = (await client.get(f"{PREFIX}/jobs/{job['job_id']}")).json()
    finally:
        await ctx.close()

    assert got["status"] == "completed" and got["report_template"] == "reviewer_report"
    states = {r["template_id"]: r for r in got["reports"]}
    assert states["reviewer_report"]["status"] == "completed"
    assert states["reviewer_report"]["role_report"] is True
    assert {s["status"] for s in states["reviewer_report"]["sections"]} == {"done"}
    assert states["author_report"]["status"] == "not_built"
    assert {s["status"] for s in states["author_report"]["sections"]} == {"pending"}
    assert wrong.status_code == 409 and more.status_code == 202
    assert {r["template_id"]: r["status"] for r in after["reports"]} == {
        "author_report": "completed", "reviewer_report": "completed",
    }  # fmt: skip


@pytest.mark.asyncio
async def test_k_panel_job_runs_an_ensemble_and_reports_once(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch, review_responder: Responder
) -> None:
    import asyncio

    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    review = ReviewApp()
    ctx = await _context(lineup_home, review_responder, review)
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:  # fmt: skip
                source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
                body = {"source_ids": [source.source_id], "program_id": "self_check",
                        "panels": 2}  # fmt: skip
                job = (await client.post(f"{PREFIX}/jobs", json=body)).json()
                ensemble_id = job["ensemble_id"]
                for _ in range(400):
                    result = (await client.get(f"/api/v1/ensembles/{ensemble_id}")).json()
                    if result["status"] != "running" and result["aggregates"]:
                        break
                    await asyncio.sleep(0.05)
                await review.worker(ctx).idle()
                got = (await client.get(f"{PREFIX}/jobs/{job['job_id']}")).json()
                reports = [await ctx.reports.latest_for_run(r) for r in result["run_ids"]]
    finally:
        await ctx.close()

    assert ensemble_id and result["status"] == "completed", result
    assert result["run_ids"][0] == job["run_id"] and len(result["run_ids"]) == 2
    assert [len(r) for r in reports] == [1, 0]  # only the first panel gets a report
    assert got["status"] == "completed" and got["ensemble_id"] == ensemble_id


def test_a_job_decision_carries_each_seat_and_the_spread() -> None:
    """Rule 8: the job view shows where the seats split, not only the decided value."""
    from apps.review.api.jobs import _decisions

    structured = {
        "decisions": {
            "merit": {"status": "decided", "title": "Merit", "value": 2, "label": "2. Weak"},
            "fit": {"status": "decided", "title": "Fit", "value": 1, "label": None},
            "repro": {"status": "decided", "title": "Repro", "value": True, "label": None},
        },
        "distributions": {
            "merit": {"p_a": 3, "p_b": 2, "p_c": 2, "p_d": 3},
            "fit": {"p_a": 1},
            "repro": {"p_a": True, "p_b": False},
        },
    }
    merit, fit, repro = _decisions(structured, ["merit", "fit", "repro"])
    assert merit.seats == {"p_a": 3, "p_b": 2, "p_c": 2, "p_d": 3} and merit.spread == 1.0
    assert fit.seats == {"p_a": 1} and fit.spread is None
    assert repro.seats == {"p_a": True, "p_b": False} and repro.spread is None
    assert _decisions({"decisions": structured["decisions"]}, [])[0].seats == {}
