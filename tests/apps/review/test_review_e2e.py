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

from apps.review.orchestrate import review_file
from apps.review.policy import ReviewPolicy
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import open_kernel
from protoneo.sources.parsers import parse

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
