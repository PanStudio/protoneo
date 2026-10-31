"""A batch keeps going past a bad submission, and the cohort ranks what completed."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from apps.review.batch import create_batch, discover_inputs, run_batch
from apps.review.cohort import build_cohort, to_csv
from apps.review.manifest import manifest
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import open_kernel
from protoneo.sources.parsers import parse

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"


@pytest.mark.asyncio
async def test_batch_continues_past_a_failure_and_ranks_the_rest(
    lineup_home: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    review_responder: Callable[[LLMRequest], dict[str, Any]],
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    packets = tmp_path / "packets"
    for key in ("p1", "p2"):
        (packets / key).mkdir(parents=True)
        shutil.copy(FIXTURE, packets / key / f"{key}.md")
    (packets / "p0").mkdir()
    (packets / "p0" / "p0.md").write_text("", encoding="utf-8")  # an empty file never ingests

    inputs = discover_inputs([packets])
    assert [k for k, _ in inputs] == ["p0", "p1", "p2"]
    ctx = await open_kernel(
        policies={}, manifests=[manifest], lineup="synthetic",
        home=lineup_home,
        db_path=lineup_home / "data" / "protoneo.db", llm=ScriptedLLM(default=review_responder),
        parse_fn=parse,
    )  # fmt: skip
    try:
        batch = await create_batch(ctx, "adaptive_venue", inputs, seed=3)
        items = await run_batch(ctx, batch.batch_id)
        cohort = await build_cohort(ctx, batch.batch_id)
    finally:
        await ctx.close()

    status = {i.item_key: i.status for i in items}
    assert status == {"p0": "failed", "p1": "completed", "p2": "completed"}
    assert next(i for i in items if i.item_key == "p0").error
    assert [r.item_key for r in cohort.rows] == ["p1", "p2", "p0"]
    assert [r.rank for r in cohort.rows] == [1, 2, None]
    assert cohort.calibration["overall_merit"]
    header = to_csv(cohort).splitlines()[0].split(",")
    assert header[:4] == ["rank", "submission", "title", "status"]
    assert "overall_merit_spread" in header and header[-2:] == ["run_id", "error"]
