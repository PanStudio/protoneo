"""RunService reads a run's spec and ledger through its memo; the state stays current."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from protoneo.runtime.loop import load_run_state


async def test_memo_state_follows_the_ledger_as_it_grows(kit: Any, tmp_path: Path) -> None:
    inner = kit.scripted()
    llm = kit.Gated(inner, block=lambda req: req.tags["kind"] == "assess")
    h = await kit.open(tmp_path / "protoneo.db", llm)
    run = await h.svc.create(kit.with_source(kit.spec(kit.SEQUENCE), h.source_id), app="generic")
    await h.svc.start(run.run_id)
    await kit.until(lambda: llm.waiting == 3)
    await h.svc.pause(run.run_id)
    llm.gate.set()
    await h.svc.executor.wait(run.run_id)

    paused = await h.svc.state(run.run_id)
    assert paused.ledger == (await load_run_state(h.store, run.run_id)).ledger
    assert paused.ledger.seq > 0

    await h.svc.run_until_done(run.run_id)
    done = await h.svc.state(run.run_id)
    assert done.ledger == (await load_run_state(h.store, run.run_id)).ledger
    assert done.ledger.seq > paused.ledger.seq
    assert (await h.svc.state(run.run_id)).ledger is done.ledger
    assert (await h.svc.record(run.run_id)).ledger is done.ledger
    await h.close()
