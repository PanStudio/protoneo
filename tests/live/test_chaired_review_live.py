"""Live: a chaired review of a real PDF against the gateway (rule 19, D-36).

The run holds at the agenda gate, the chair puts one question to the whole panel, the
debate answers it, and the report builds. The record lands in the real store under
``$PROTONEO_HOME``. The input is ``PROTONEO_LIVE_INPUT`` and the program is
``PROTONEO_LIVE_PROGRAM`` (default ``venuex27``).
"""

from __future__ import annotations

import os
import time
from collections import defaultdict
from pathlib import Path

import pytest

from apps.review.analysis.worker import analysis_worker
from apps.review.chair import CHAIR_ID
from apps.review.intake.submissions import compute_compliance
from apps.review.jobs import LaunchRequest, launch
from apps.review.manifest import ReviewApp
from apps.review.orchestrate import finish_run
from apps.review.programs.store import ProgramStore
from protoneo.api.v1.schemas import InterventionRequest
from protoneo.runtime.context import build_context
from protoneo.sdk import IngestOptions, vision_options
from protoneo.store.paths import protoneo_home

MIN_VERIFIED = 0.9


async def test_chaired_review_live() -> None:
    chosen = os.environ.get("PROTONEO_LIVE_INPUT")
    if not chosen:
        pytest.skip("set PROTONEO_LIVE_INPUT to a PDF")
    path = Path(chosen).expanduser()
    program_id = os.environ.get("PROTONEO_LIVE_PROGRAM", "venuex27")
    ctx = await build_context(protoneo_home(), None, manifests=[ReviewApp().manifest()])
    try:
        started = time.monotonic()
        program = await ProgramStore(ctx).get(program_id)
        options = IngestOptions(vlm=vision_options(ctx.lineup, ctx.llm))
        source = await ctx.sources.ingest_file(path, options)
        assert source.status == "ready", source.error
        await compute_compliance(ctx, program, [source.source_id])
        await analysis_worker(ctx).wait(source.source_id, program_id=program_id)
        intake_done = time.monotonic()

        job = await launch(ctx, LaunchRequest(
            source_ids=[source.source_id], program_id=program_id, role="reviewer",
            chair=True, gates=["assessments"],
        ))  # fmt: skip
        run_id = job.run_id
        await ctx.runs.executor.wait(run_id)
        run = await ctx.store.runs.get(run_id)
        assert run is not None and run.status == "awaiting_human", run and run.status
        independent_done = time.monotonic()

        state = await ctx.runs.state(run_id)
        panel = [p.participant_id for p in state.spec.participants if "assess" in p.capabilities]
        await ctx.runs.intervene(run_id, InterventionRequest(
            text="Which single claim in this paper is least supported by its evidence, and "
                 "what measurement would settle it?",
            kind="question", addressed_to=panel,
        ))  # fmt: skip
        gate = next(t for t in await ctx.store.turns.list_for_run(run_id)
                    if t.status == "awaiting_human" and t.participant_id == CHAIR_ID)  # fmt: skip
        await ctx.runs.respond_human(run_id, gate.turn_id, {"output": {"events": []}})
        await ctx.runs.executor.wait(run_id)
        panel_done = time.monotonic()

        await finish_run(ctx, run_id)
        done = time.monotonic()

        record = await ctx.runs.record(run_id)
        assert record.run.status == "completed", record.run.error
        turns = await ctx.store.turns.list_for_run(run_id)
        by_phase: dict[str, list[str]] = defaultdict(list)
        for t in turns:
            by_phase[t.phase].append(
                f"{t.participant_id} {round((t.latency_ms or 0) / 1000)}s "
                f"{t.usage.get('prompt_tokens')}pt"
            )
        stances = [(e.speaker, e.criterion_id, e.value) for e in record.ledger.events
                   if e.kind == "stance"]  # fmt: skip
        claims = [e for e in record.ledger.events if e.citations]
        checked = [c.status for e in claims for c in e.citations]
        verified = checked.count("verified") / max(1, len(checked))
        print(
            f"\n{path.name}: intake {intake_done - started:.0f} s, independent "
            f"{independent_done - intake_done:.0f} s, debate and synthesis "
            f"{panel_done - independent_done:.0f} s, report {done - panel_done:.0f} s\n"
            f"job {job.job_id}\nturns {dict(by_phase)}\nstances {stances}\n"
            f"quotes verified {verified:.2f} of {len(checked)}"
        )
        assert verified >= MIN_VERIFIED
    finally:
        await ctx.close()
