"""Cancel, pause and resume, and budget stops (§12.2)."""

from __future__ import annotations

from pathlib import Path
from typing import Any


async def test_cancel_during_step_cancels_in_flight_turns(kit: Any, tmp_path: Path) -> None:
    llm = kit.Gated(kit.scripted(), block=lambda req: True)
    h = await kit.open(tmp_path / "protoneo.db", llm)
    run = await h.svc.create(kit.with_source(kit.spec(kit.INDEPENDENT), h.source_id), app="generic")
    await h.svc.start(run.run_id)
    await kit.until(lambda: llm.waiting == 3)

    await h.svc.cancel(run.run_id)

    row = await h.store.runs.get(run.run_id)
    assert row is not None and row.status == "cancelled"
    turns = await h.store.turns.list_for_run(run.run_id)
    assert len(turns) == 3 and {t.status for t in turns} == {"cancelled"}
    assert [s.status for s in await h.store.steps.list_for_run(run.run_id)] == ["cancelled"]
    assert await h.store.ledger.read(run.run_id) == []
    events = [e.type for e in await h.store.events.read_after(run.run_id)]
    assert events[-1] == "run_cancelled"
    await h.close()


async def test_pause_after_step_blocks_new_steps_until_resume(kit: Any, tmp_path: Path) -> None:
    inner = kit.scripted()
    llm = kit.Gated(inner, block=lambda req: req.tags["kind"] == "assess")
    h = await kit.open(tmp_path / "protoneo.db", llm)
    run = await h.svc.create(kit.with_source(kit.spec(kit.SEQUENCE), h.source_id), app="generic")
    await h.svc.start(run.run_id)
    await kit.until(lambda: llm.waiting == 3)

    await h.svc.pause(run.run_id)
    llm.gate.set()
    await h.svc.executor.wait(run.run_id)

    row = await h.store.runs.get(run.run_id)
    assert row is not None and row.status == "paused"
    steps = await h.store.steps.list_for_run(run.run_id)
    assert [s.status for s in steps] == ["completed"]
    assert inner.count(kind="synthesize") == 0

    row = await h.svc.run_until_done(run.run_id)
    assert row.status == "completed"
    assert len(await h.store.steps.list_for_run(run.run_id)) == 2
    assert (inner.count(kind="assess"), inner.count(kind="synthesize")) == (3, 1)
    await h.close()


async def test_max_turns_stops_with_budget_and_keeps_partial_record(
    kit: Any, tmp_path: Path
) -> None:
    llm = kit.scripted()
    h = await kit.open(tmp_path / "protoneo.db", llm)
    spec = kit.with_source(kit.spec(kit.INDEPENDENT, max_turns=2), h.source_id)
    run = await h.svc.create(spec, app="generic")

    row = await h.svc.run_until_done(run.run_id)

    assert row.status == "completed"
    assert (row.stop_reason or "").startswith("budget")
    assert len(llm.calls) == 2
    turns = await h.store.turns.list_for_run(run.run_id)
    assert sorted(t.status for t in turns) == ["accepted", "accepted", "skipped"]
    assert [s.status for s in await h.store.steps.list_for_run(run.run_id)] == ["stopped"]
    ledger = await h.store.ledger.read(run.run_id)
    assert [(r.kind, r.speaker) for r in ledger if r.speaker != "system"] == [
        ("stance", "p_a"),
        ("stance", "p_b"),
    ]
    assert [r.kind for r in ledger if r.speaker == "system"] == ["decision"]
    assert row.usage["turns"] == 2
    await h.close()
