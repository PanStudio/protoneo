"""Review orchestration on the kernel: ingest, cast, run, report, write outputs.

``review_file`` takes one document through the program's protocol
(``sequence[independent, moderated_debate, synthesize]`` for
``adaptive_venue``), then writes the author report and the metrics under
``$PROTONEO_HOME/reports/<run_id>/``. ``resume_run`` continues a run that a
killed process left behind; the runtime re-executes only turns that never
committed (I-7). ``finish_run`` rebuilds the outputs of a stopped run.

The spec carries a snapshot of the program in ``meta.program``, so a report
built later follows the program as launched even if a custom program has
changed since.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from apps.review.audit import audit_report
from apps.review.casting import cast_from_lineup, participant_id_for
from apps.review.chair import GateId, chair_participant, with_gates
from apps.review.intake.submissions import compute_compliance
from apps.review.judge import judge_enabled
from apps.review.pinned import SNAPSHOT_KEY, run_lineup, snapshot
from apps.review.programs import Program
from apps.review.programs.cache import program_cache
from apps.review.programs.store import ProgramStore
from apps.review.reports import TEMPLATES, reports_for_role, template_for
from apps.review.summary import ReviewSummary, summarize
from protoneo.sdk import (
    Conflict,
    EventRow,
    IngestOptions,
    KernelContext,
    NotFound,
    RunRecord,
    RunSpec,
    ValidationFailed,
    vision_options,
)

__all__ = [
    "APP",
    "ReviewResult",
    "RunPrograms",
    "build_spec",
    "finish_run",
    "output_dir",
    "program_for_run",
    "provenance_notes",
    "resume_run",
    "review_file",
    "role_reports",
    "write_report",
]

APP = "review"
POLICY = "review"
JUDGED = "reviewer_report"
"""The report the lineup's judge audits: the review as the venue receives it."""

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReviewResult:
    run_id: str
    status: str
    out_dir: Path
    metrics_path: Path
    summary: ReviewSummary
    reports: dict[str, tuple[Path, str]]
    """Template ID to the written Markdown and the report status, in program order."""


def output_dir(ctx: KernelContext, run_id: str) -> Path:
    return ctx.home / "reports" / run_id


async def build_spec(
    ctx: KernelContext,
    source_ids: list[str],
    *,
    program: Program,
    seed: int,
    title: str | None = None,
    meta: dict[str, Any] | None = None,
    compliance: dict[str, Any] | None = None,
    chair: bool = False,
    gates: Sequence[GateId] = (),
) -> RunSpec:
    """The run spec for ``source_ids`` (the first is the main document) under ``program``,
    cast from the context's lineup. ``meta`` adds to the program id and snapshot.
    ``compliance`` is the intake result the panel reads in its rules. ``chair`` seats a
    human chair and ``gates`` adds the holds they answer (D-31)."""
    if ctx.lineup is None:
        raise ValidationFailed("a review needs a lineup: pass --lineup or set PROTONEO_LINEUP")
    if not source_ids:
        raise ValidationFailed("a review needs at least one source")
    if program.status != "confirmed":
        raise Conflict(
            f"program {program.program_id!r} is a draft; review it and confirm it before use"
        )
    if title is None:
        title = (await ctx.sources.summary(source_ids[0])).title
    full_meta = {
        "role": "author", **(meta or {}), "program_id": program.program_id,
        "program": program.model_dump(mode="json"), "chair": chair,
        SNAPSHOT_KEY: snapshot(ctx.lineup),
    }  # fmt: skip
    full_meta["provenance_notes"] = provenance_notes(program, full_meta)
    participants = cast_from_lineup(program, ctx.lineup)
    if chair:
        participants.append(chair_participant())
    return RunSpec(
        app=APP, title=title, sources=list(source_ids), criteria=program.criteria,
        participants=participants, protocol=with_gates(program.protocol, gates),
        policy=POLICY, seed=seed,
        lineup=ctx.lineup.name, meta=full_meta,
        policy_params=_policy_params(program, compliance),
    )  # fmt: skip


def _policy_params(program: Program, compliance: dict[str, Any] | None) -> dict[str, Any]:
    """What ReviewPolicy renders into the panel's rules: the venue the program targets and
    the intake compliance result."""
    params: dict[str, Any] = {}
    scoped = {participant_id_for(r.role_id): r.criteria for r in program.panel if r.criteria}
    if scoped:
        params["seat_criteria"] = scoped
    if program.venue:
        params["venue"] = program.venue.model_dump(mode="json")
    if compliance is not None:
        params["compliance"] = compliance
    return params


def role_reports(program: Program, spec: RunSpec) -> list[str]:
    """The reports a run builds on completion: the one its job role reads. In an ensemble
    only the first panel gets a report; the other panels feed the agreement statistics."""
    if spec.meta.get("ensemble_index", 0) != 0:
        return []
    return reports_for_role(program, str(spec.meta.get("role") or "author"))


def provenance_notes(program: Program, meta: dict[str, Any]) -> list[str]:
    """Footer lines the kernel prints in every report provenance."""
    notes = [f"Program: {program.name} (`{program.program_id}`, {program.kind})"]
    notes.append(f"Requested for the {meta.get('role', 'author')} role")
    if meta.get("chair"):
        notes.append("Chaired by a human, whose interventions are in the record")
    return notes


async def program_for_run(ctx: KernelContext, spec: RunSpec) -> Program:
    """The program a run was launched with: its snapshot, else the stored program."""
    snapshot = spec.meta.get("program")
    if isinstance(snapshot, dict):
        return program_cache(ctx).snapshot(snapshot, origin=f"program snapshot of {spec.title!r}")
    return await ProgramStore(ctx).get(_stored_program_id(spec))


class RunPrograms:
    """``program_for_run`` across the runs of one read. Snapshots resolve through the
    context's ProgramCache, one instance per distinct program, so a caller may key
    per-program work on identity. A run without a snapshot reads its stored program
    once per program id."""

    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._stored: dict[str, Program] = {}

    async def of(self, spec: RunSpec) -> Program:
        if isinstance(spec.meta.get("program"), dict):
            return await program_for_run(self._ctx, spec)
        program_id = _stored_program_id(spec)
        if program_id not in self._stored:
            self._stored[program_id] = await program_for_run(self._ctx, spec)
        return self._stored[program_id]


def _stored_program_id(spec: RunSpec) -> str:
    return str(spec.meta.get("program_id", "adaptive_venue"))


async def review_file(
    ctx: KernelContext, path: Path, *, program_id: str, seed: int = 0
) -> ReviewResult:
    """Ingest ``path``, run the review to its end, and write its outputs."""
    program = await ProgramStore(ctx).get(program_id)
    options = IngestOptions(vlm=vision_options(ctx.lineup, ctx.llm))
    source = await ctx.sources.ingest_file(path, options)
    if source.status != "ready":
        raise ValidationFailed(f"ingest of {path.name} failed: {source.error}")
    sources = [source.source_id]
    compliance = await compute_compliance(ctx, program, sources)
    spec = await build_spec(
        ctx, sources, program=program, seed=seed, meta={"input": path.name},
        compliance=compliance.model_dump(mode="json"),
    )  # fmt: skip
    run = await ctx.runs.create(spec, app=APP)
    return await resume_run(ctx, run.run_id)


async def resume_run(ctx: KernelContext, run_id: str) -> ReviewResult:
    """Continue ``run_id`` until it stops, then write its outputs."""
    run = await ctx.store.runs.get(run_id)
    if run is None or run.app != APP:
        raise NotFound(f"no review run {run_id!r}")
    await ctx.runs.run_until_done(run_id)
    return await finish_run(ctx, run_id)


async def finish_run(
    ctx: KernelContext, run_id: str, templates: list[str] | None = None
) -> ReviewResult:
    """Write the metrics and, for a completed run, its reports: ``templates``, or by
    default the one report the run's role reads (``reports_for_role``). A reviewer report
    is then audited when the lineup has a judge phase (``apps.review.judge``)."""
    record = await ctx.runs.record(run_id)
    out = output_dir(ctx, run_id)
    out.mkdir(parents=True, exist_ok=True)
    metrics_path = out / "metrics.json"
    metrics_path.write_text(_dump(record.metrics.model_dump(mode="json")), encoding="utf-8")
    program = await program_for_run(ctx, record.spec)
    if templates is None:
        templates = role_reports(program, record.spec)
    reports: dict[str, tuple[Path, str]] = {}
    if record.run.status == "completed":
        for template_id in templates:
            if template_id in TEMPLATES:
                reports[template_id] = await write_report(ctx, record, out, program, template_id)
        if JUDGED in reports and judge_enabled(run_lineup(ctx, record.spec)):
            await _judge(ctx, record, out, program)
        record = await ctx.runs.record(run_id)
    summary = summarize(record, run_lineup(ctx, record.spec))
    (out / "summary.json").write_text(_dump(summary.model_dump(mode="json")), encoding="utf-8")
    return ReviewResult(
        run_id=run_id, status=record.run.status, out_dir=out, metrics_path=metrics_path,
        summary=summary, reports=reports,
    )  # fmt: skip


async def write_report(
    ctx: KernelContext, record: RunRecord, out: Path, program: Program, template_id: str
) -> tuple[Path, str]:
    """Build a new revision of one report and write its Markdown as ``<template_id>.md``."""
    lineup = run_lineup(ctx, record.spec)
    if lineup is None:
        raise ValidationFailed(f"the {template_id} needs a lineup for its writer")
    template = template_for(template_id, program, lineup)
    spans = [s for sid in record.spec.sources for s in await ctx.sources.spans(sid)]

    def publish(row: EventRow) -> None:
        ctx.events.publish([row])

    report = await ctx.reports.build(record.run.run_id, template, spans=spans, on_event=publish)
    path = out / f"{template_id}.md"
    path.write_text(report.body, encoding="utf-8")
    return path, report.status


async def _judge(ctx: KernelContext, record: RunRecord, out: Path, program: Program) -> None:
    """Audit the completed reviewer report with the lineup's judge, repair the sections a
    grounded major finding names once and recheck once (``apps.review.audit``), then write
    ``judge.json`` and, after a repair, the new ``reviewer_report.md``. The audits are
    recorded on the run; a judge that fails never fails the run."""
    report = await ctx.reports.latest(record.run.run_id, JUDGED)
    lineup = run_lineup(ctx, record.spec)
    if report is None or report.status != "completed" or lineup is None:
        return
    venue = program.venue.name if program.venue else program.name

    def publish(row: EventRow) -> None:
        ctx.events.publish([row])

    try:
        spans = [s for sid in record.spec.sources for s in await ctx.sources.spans(sid)]
        first, recheck = await audit_report(
            ctx, record, report, spans, venue, program, lineup, publish
        )
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("judging the reviewer report of %s failed", record.run.run_id)
        return
    audits = {"audit": first.model_dump(mode="json")}
    if recheck is not None:
        audits["recheck"] = recheck.model_dump(mode="json")
        latest = await ctx.reports.latest(record.run.run_id, JUDGED)
        if latest is not None:
            (out / f"{JUDGED}.md").write_text(latest.body, encoding="utf-8")
    (out / "judge.json").write_text(_dump(audits), encoding="utf-8")


def _dump(data: Any) -> str:
    return json.dumps(data, indent=2, sort_keys=True, default=str) + "\n"
