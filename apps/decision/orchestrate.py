"""Decision runs on the kernel: ingest, cast, run ``sequence[independent, adversarial, vote]``,
then write the ADR review and the metrics under ``$PROTONEO_HOME/reports/<run_id>/``.

The spec keeps a snapshot of the program and the options in ``meta``, so a report built
later follows the run as launched.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from apps.decision.casting import cast_panel
from apps.decision.program import (
    DecisionProgram,
    Option,
    criteria_for,
    load_program,
    validate_program,
)
from apps.decision.report import ADR_REPORT, adr_template
from protoneo.sdk import (
    EventRow,
    IngestOptions,
    KernelContext,
    NotFound,
    ProtocolSpec,
    RunRecord,
    RunSpec,
    ValidationFailed,
    vision_options,
)

__all__ = [
    "APP",
    "DecisionResult",
    "build_spec",
    "decide_file",
    "finish_run",
    "program_for_spec",
    "protocol_for",
    "resume_run",
]

APP = "decision"
POLICY = "decision"


@dataclass(frozen=True)
class DecisionResult:
    run_id: str
    status: str
    stop_reason: str | None
    out_dir: Path
    report_path: Path | None
    report_status: str | None
    record: RunRecord


def protocol_for(program: DecisionProgram) -> ProtocolSpec:
    return ProtocolSpec(
        name="sequence",
        params={
            "phases": [
                {"name": "independent"},
                {"name": "adversarial", "params": {"rounds": program.rounds}},
                {"name": "vote"},
            ]
        },
    )


def build_spec(
    ctx: KernelContext,
    source_id: str,
    *,
    program: DecisionProgram,
    options: list[Option],
    seed: int,
    title: str,
    meta: dict[str, Any] | None = None,
) -> RunSpec:
    if ctx.lineup is None:
        raise ValidationFailed("a decision needs a lineup: pass --lineup or set PROTONEO_LINEUP")
    plain = [o.model_dump() for o in options]
    return RunSpec(
        app=APP, title=title, sources=[source_id], criteria=criteria_for(options),
        participants=cast_panel(program, options, ctx.lineup), protocol=protocol_for(program),
        policy=POLICY, seed=seed, lineup=ctx.lineup.name, policy_params={"options": plain},
        meta={**(meta or {}), "program_id": program.program_id,
              "program": program.model_dump(mode="json"), "options": plain},
    )  # fmt: skip


def program_for_spec(spec: RunSpec) -> DecisionProgram:
    snapshot = spec.meta.get("program")
    if isinstance(snapshot, dict):
        return validate_program(snapshot, f"snapshot of {spec.title!r}")
    return load_program(str(spec.meta.get("program_id", "adr")))


async def decide_file(
    ctx: KernelContext,
    path: Path,
    *,
    options: list[Option],
    program_id: str = "adr",
    seed: int = 0,
) -> DecisionResult:
    program = load_program(program_id)
    options = IngestOptions(vlm=vision_options(ctx.lineup, ctx.llm))
    source = await ctx.sources.ingest_file(path, options)
    if source.status != "ready":
        raise ValidationFailed(f"ingest of {path.name} failed: {source.error}")
    title = (await ctx.sources.summary(source.source_id)).title or path.stem
    spec = build_spec(
        ctx, source.source_id, program=program, options=options, seed=seed, title=title,
        meta={"input": path.name},
    )  # fmt: skip
    run = await ctx.runs.create(spec, app=APP)
    return await resume_run(ctx, run.run_id)


async def resume_run(ctx: KernelContext, run_id: str) -> DecisionResult:
    run = await ctx.store.runs.get(run_id)
    if run is None or run.app != APP:
        raise NotFound(f"no decision run {run_id!r}")
    await ctx.runs.run_until_done(run_id)
    return await finish_run(ctx, run_id)


async def finish_run(ctx: KernelContext, run_id: str) -> DecisionResult:
    """Write the metrics and, for a completed run, the ADR review."""
    record = await ctx.runs.record(run_id)
    out = ctx.home / "reports" / run_id
    out.mkdir(parents=True, exist_ok=True)
    metrics = json.dumps(record.metrics.model_dump(mode="json"), indent=2, sort_keys=True)
    (out / "metrics.json").write_text(metrics + "\n", encoding="utf-8")
    path: Path | None = None
    status: str | None = None
    if record.run.status == "completed":
        if ctx.lineup is None:
            raise ValidationFailed("the ADR review needs a lineup for its writer")
        template = adr_template(program_for_spec(record.spec), ctx.lineup)
        spans = [s for sid in record.spec.sources for s in await ctx.sources.spans(sid)]

        def publish(row: EventRow) -> None:
            ctx.events.publish([row])

        report = await ctx.reports.build(run_id, template, spans=spans, on_event=publish)
        path, status = out / f"{ADR_REPORT}.md", report.status
        path.write_text(report.body, encoding="utf-8")
        record = await ctx.runs.record(run_id)
    return DecisionResult(
        run_id=run_id, status=record.run.status, stop_reason=record.run.stop_reason,
        out_dir=out, report_path=path, report_status=status, record=record,
    )  # fmt: skip
