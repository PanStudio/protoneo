"""Live: a reviewer-role review under review policy version 2, through the audit.

Runs the synthetic systems paper under ``measurement_venue`` with the reviewer report in a
scratch data root, against the gateway and the lineup in ``PROTONEO_LINEUP``. Checks the
record's shape, not prose quality (that is the eval harness's job): concerns carry their
kind and only limiting kinds are weaknesses, no case for rejection is recorded, the
synthesis disposes of every major concern, the report reaches the writer through the
synthesis, every audit finding has a disposition, and a repair changes no rating.
Expect several minutes.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

import pytest

from apps.review.audit import unresolved
from apps.review.judge import judgments
from apps.review.manifest import manifest
from apps.review.orchestrate import build_spec, finish_run
from apps.review.policy.contracts import LIMITING_KINDS
from apps.review.programs import load_program
from apps.review.programs.store import ProgramStore
from protoneo.sdk import IngestOptions, open_kernel

FIXTURE = Path(__file__).parents[1] / "fixtures" / "sources" / "synthetic_systems_paper.md"


@pytest.mark.asyncio
async def test_reviewer_review_records_kinds_dispositions_and_an_acting_audit(
    tmp_path: Path,
) -> None:
    name = os.environ.get("PROTONEO_LINEUP", "lab-dev")
    real = Path(os.environ.get("PROTONEO_HOME", "~/.protoneo")).expanduser()
    (tmp_path / "lineups").mkdir()
    shutil.copy(real / "lineups" / f"{name}.yaml", tmp_path / "lineups" / f"{name}.yaml")
    started = time.monotonic()
    ctx = await open_kernel(policies={}, manifests=[manifest], lineup=name, home=tmp_path,
                            db_path=tmp_path / "data" / "protoneo.db")  # fmt: skip
    try:
        base = load_program("measurement_venue").model_dump(mode="json")
        program = await ProgramStore(ctx).create(
            base | {"program_id": "live_quality", "source": "custom",
                    "reports": ["reviewer_report"]}
        )  # fmt: skip
        source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
        spec = await build_spec(ctx, [source.source_id], program=program, seed=0,
                                meta={"role": "reviewer"})  # fmt: skip
        run = await ctx.runs.create(spec, app="review")
        await ctx.runs.run_until_done(run.run_id)
        result = await finish_run(ctx, run.run_id)
        record = await ctx.runs.record(run.run_id)
        audits = await judgments(ctx, run.run_id)
        report = await ctx.reports.latest(run.run_id, "reviewer_report")
    finally:
        await ctx.close()

    assert result.status == "completed", record.run.stop_reason
    claims = [e for e in record.ledger.events if e.kind == "claim" and e.speaker != "system"]
    assert not any("reject_case" in e.tags for e in claims)
    for ev in claims:
        if "weakness" in ev.tags:
            assert ev.ext["review"]["kind"] in LIMITING_KINDS
    major = {
        e.event_id for e in claims
        if "weakness" in e.tags and record.ledger.is_valid(e.event_id)
        and e.ext["review"]["severity"] in ("major", "critical")
    }  # fmt: skip
    [synthesis] = [e for e in record.ledger.events if "synthesis" in e.tags][-1:]
    disposed = {x for d in synthesis.ext["synthesis"]["dispositions"] for x in d["events"]}
    assert major <= disposed

    assert report is not None and report.status == "completed"
    decided = {k: v.value for k, v in record.decisions.items()}
    for cid, value in decided.items():
        assert report.structured["decisions"][cid]["value"] == value
    summary = json.loads((result.out_dir / "summary.json").read_text(encoding="utf-8"))
    audit = audits.get("reviewer_report")
    print(json.dumps({
        "run": run.run_id, "seconds": round(time.monotonic() - started),
        "decisions": decided, "usage_by_role": summary.get("usage_by_role"),
        "kinds": sorted({e.ext.get("review", {}).get("kind", "") for e in claims} - {""}),
        "dispositions": synthesis.ext["synthesis"]["dispositions"],
        "audit": None if audit is None else {
            "revision": audit.revision, "findings": len(audit.findings),
            "statuses": [d.status for d in audit.dispositions],
            "unresolved_major": len(unresolved(audit)),
        },
    }, indent=1, default=str))  # fmt: skip
    if audit is not None:
        assert audit.status == "completed"
        assert len(audit.dispositions) == len(audit.findings)
        assert audit.report_id == report.report_id
