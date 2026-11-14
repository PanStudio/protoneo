"""The review pipeline end to end on the synthetic paper, with ScriptedLLM and no network.

Ingest, casting from a synthetic lineup, sequence[independent, moderated_debate,
synthesize], kernel decisions, the author report and the metrics all run through
``apps.review.orchestrate`` exactly as the CLI drives them.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from apps.review.orchestrate import output_dir, program_for_run, review_file, write_report
from apps.review.pinned import SNAPSHOT_KEY, pinned, run_lineup
from apps.review.policy import ReviewPolicy
from protoneo.llm.lineup import Lineup
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import open_kernel
from protoneo.sources.parsers import parse
from tests.apps.review.conftest import LINEUP_YAML

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"


def _decision_table(markdown: str) -> dict[str, str]:
    section = markdown.split("## Decisions", 1)[1].split("\n## ", 1)[0]
    rows = [r for r in section.splitlines() if r.startswith("| ") and "---" not in r][1:]
    return {cells[0]: cells[1] for cells in (
        [c.strip() for c in r.strip("|").split("|")] for r in rows)}  # fmt: skip


@pytest.mark.asyncio
async def test_review_pipeline_end_to_end(
    lineup_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    review_responder: Callable[[LLMRequest], dict[str, Any]],
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    llm = ScriptedLLM(default=review_responder)
    ctx = await open_kernel(
        policies={"review": ReviewPolicy()}, lineup="synthetic", home=lineup_home,
        db_path=lineup_home / "data" / "protoneo.db", llm=llm, parse_fn=parse,
    )  # fmt: skip
    try:
        result = await review_file(ctx, FIXTURE, program_id="adaptive_venue", seed=3)
        record = await ctx.runs.record(result.run_id)
    finally:
        await ctx.close()

    assert result.status == "completed", record.run.stop_reason
    decisions = record.decisions
    assert list(decisions) == [c.criterion_id for c in record.spec.criteria]
    assert all(ev.value is not None for ev in decisions.values())
    assert decisions["overall_merit"].ext["distribution"]["p_skeptic"] == 4

    report_path, report_status = result.reports["author_report"]
    assert report_status == "completed"
    table = _decision_table(report_path.read_text(encoding="utf-8"))
    for cid, ev in decisions.items():
        crit = record.spec.criterion(cid)
        label = crit.scale.label_for(ev.value)
        shown = f"{ev.value} ({label})" if label and label != str(ev.value) else str(ev.value)
        assert table[crit.title] == shown

    metrics = json.loads(result.metrics_path.read_text(encoding="utf-8"))
    assert metrics["citation_verification_rate"] == 1.0
    summary = result.summary
    assert summary.debate_steps >= 1
    assert summary.unresolved_cruxes == ["The panel disagrees on overall_merit."]
    assert summary.model_loads["dyn"] == ["dyn/fast-model", "dyn/big-model"]
    assert llm.count(kind="write") == 1  # one turn writes every section


@pytest.mark.asyncio
async def test_a_job_keeps_the_lineup_it_launched_with(
    lineup_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    review_responder: Callable[[LLMRequest], dict[str, Any]],
) -> None:
    # D-43: Settings switches the active lineup; a job's writer still comes from its own.
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    other = LINEUP_YAML.replace("name: synthetic", "name: other").replace(
        "report_writer: big", "report_writer: mid"
    )
    (lineup_home / "lineups" / "other.yaml").write_text(other, encoding="utf-8")
    llm = ScriptedLLM(default=review_responder)
    ctx = await open_kernel(
        policies={"review": ReviewPolicy()}, lineup="synthetic", home=lineup_home,
        db_path=lineup_home / "data" / "protoneo.db", llm=llm, parse_fn=parse,
    )  # fmt: skip
    try:
        result = await review_file(ctx, FIXTURE, program_id="adaptive_venue", seed=3)
        ctx.lineups.use(Lineup.load("other", home=lineup_home))
        record = await ctx.runs.record(result.run_id)
        program = await program_for_run(ctx, record.spec)
        await write_report(ctx, record, output_dir(ctx, result.run_id), program, "author_report")
        writes = [r.model for r in llm.calls if r.tags.get("kind") == "write"]
        assert writes == ["dyn/big-model", "dyn/big-model"]
        assert pinned(record.spec) and run_lineup(ctx, record.spec).name == "synthetic"  # type: ignore[union-attr]
        # A run from before snapshots resolves from the active lineup, and says so.
        meta = {k: v for k, v in record.spec.meta.items() if k != SNAPSHOT_KEY}
        old = record.spec.model_copy(update={"meta": meta})
        assert not pinned(old) and run_lineup(ctx, old) is ctx.lineup
    finally:
        await ctx.close()
