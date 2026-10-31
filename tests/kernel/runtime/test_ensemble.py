"""Ensembles (§11): varied runs, aggregates by hand, a failed panel flagged not fatal."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from protoneo.ensemble.runner import EnsembleRunner
from protoneo.ensemble.spec import EnsembleSpec
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest

POOL = ["local/m", "local/n", "local/o"]


def _responder(order: list[str], bad: set[str]) -> Any:
    def reply(req: LLMRequest) -> dict[str, Any]:
        run = req.tags["run_id"]
        if run in bad:
            raise RuntimeError("panel down")
        if req.tags["kind"] == "synthesize":
            return {"events": []}
        shift = order.index(run)  # run i shifts every stance by i, so its median is 2 + i
        value = {"p_a": 1, "p_b": 2, "p_c": 3}[req.tags["participant_id"]] + shift
        return {"events": [{
            "local_id": "s", "kind": "stance", "targets": [], "addressed_to": [],
            "criterion_id": "q1", "text": "ok", "value": min(value, 4), "confidence": 0.5,
            "citations": [], "tags": [], "ext": {"outcome": None},
        }]}  # fmt: skip

    return reply


async def _ensemble(kit: Any, tmp_path: Path, *, fail_second: bool) -> tuple[Any, Any, list[str]]:
    order: list[str] = []
    bad: set[str] = set()
    h = await kit.open(tmp_path / "db.sqlite", ScriptedLLM(default=_responder(order, bad)))
    base = kit.with_source(kit.spec(kit.INDEPENDENT), h.source_id)
    runner = EnsembleRunner(h.store, h.svc, None)
    created = await runner.create(EnsembleSpec(base=base, k=3, model_pool=POOL), app="generic")
    order += created.run_ids
    if fail_second:
        bad.add(created.run_ids[1])
    return h, await runner.run(created.ensemble_id), created.run_ids


async def test_three_varied_runs_and_hand_computed_aggregates(kit: Any, tmp_path: Path) -> None:
    h, result, run_ids = await _ensemble(kit, tmp_path, fail_second=False)
    specs = [await h.svc.record(r) for r in run_ids]
    assert len({r.spec.seed for r in specs}) == 3
    assert len({tuple(p.model for p in r.spec.participants) for r in specs}) == 3
    (q1,) = result.aggregates
    assert q1.values == [2, 3, 4] and q1.median == 3
    assert q1.iqr == pytest.approx(1.0) and q1.agreement == pytest.approx(1 - 1 / 3)
    assert q1.alpha is not None and result.status == "completed" and result.flags == []
    await h.close()


async def test_a_failed_panel_is_flagged_not_fatal(kit: Any, tmp_path: Path) -> None:
    h, result, run_ids = await _ensemble(kit, tmp_path, fail_second=True)
    assert f"panel_failed:{run_ids[1]}" in result.flags
    assert result.status == "completed"
    (q1,) = result.aggregates
    assert q1.values == [2, None, 4] and q1.median == 2
    await h.close()
