"""I-6 and I-7: a run killed mid-step resumes without re-executing accepted turns."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from protoneo.core.canonical import canonical_json
from protoneo.core.ids import SequentialIds, use_id_generator
from protoneo.store import EventRow, LedgerRow, Store

PARTICIPANTS = ("p_a", "p_b", "p_c", "p_syn")


def _content(rows: list[LedgerRow]) -> str:
    plain: list[dict[str, Any]] = []
    for r in rows:
        d = dict(vars(r))
        d.pop("created_at")
        plain.append(d)
    return canonical_json(plain)


async def _ledger(db: Path, run_id: str) -> list[LedgerRow]:
    store = await Store.open(db)
    try:
        return await store.ledger.read(run_id)
    finally:
        await store.close()


async def _reference(kit: Any, db: Path) -> tuple[str, list[LedgerRow]]:
    with use_id_generator(SequentialIds()):
        h = await kit.open(db, kit.scripted())
        spec = kit.with_source(kit.spec(kit.SEQUENCE, max_concurrency=1), h.source_id)
        run = await h.svc.create(spec, app="generic")
    row = await h.svc.run_until_done(run.run_id)
    assert row.status == "completed"
    await h.close()
    return run.run_id, await _ledger(db, run.run_id)


async def test_killed_run_resumes_without_reexecuting_accepted_turns(
    kit: Any, tmp_path: Path
) -> None:
    ref_id, ref_ledger = await _reference(kit, tmp_path / "ref" / "protoneo.db")

    db = tmp_path / "run" / "protoneo.db"
    llm = kit.scripted()
    with use_id_generator(SequentialIds()):
        h = await kit.open(db, llm)
        spec = kit.with_source(kit.spec(kit.SEQUENCE, max_concurrency=1), h.source_id)
        run = await h.svc.create(spec, app="generic")
    run_id = run.run_id
    assert run_id == ref_id

    accepted: list[EventRow] = []

    def kill_after_second(row: EventRow) -> None:
        if row.type == "turn_accepted":
            accepted.append(row)
            if len(accepted) == 2:
                task = h.svc.executor.task(run_id)
                assert task is not None
                task.cancel()

    h.events.add_listener(kill_after_second)
    row = await h.svc.run_until_done(run_id)
    assert row.status == "running"
    assert [llm.count(participant_id=p) for p in PARTICIPANTS] == [1, 1, 0, 0]
    statuses = sorted(t.status for t in await h.store.turns.list_for_run(run_id))
    assert statuses[:2] == ["accepted", "accepted"] and statuses[2] in ("pending", "running")
    await h.close()

    h2 = await kit.open(db, llm, ingest=False)
    assert await h2.svc.recover() == [run_id]
    await h2.svc.executor.wait(run_id)
    final = await h2.store.runs.get(run_id)
    assert final is not None and final.status == "completed"
    # Every turn ran exactly once across both processes (I-7).
    assert [llm.count(participant_id=p) for p in PARTICIPANTS] == [1, 1, 1, 1]
    turns = await h2.store.turns.list_for_run(run_id)
    assert {t.status for t in turns} == {"accepted"} and len(turns) == 4
    await h2.close()

    ledger = await _ledger(db, run_id)
    assert len(ledger) == len(ref_ledger) == 5  # three stances, one note, one decision
    assert _content(ledger) == _content(ref_ledger)
