"""I-4: a turn's artifacts, turn row, ledger rows, usage and events commit together."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from protoneo.store import Store


async def _count(store: Store, table: str) -> int:
    row = await store.db.fetchone(f"SELECT COUNT(*) FROM {table}")
    assert row is not None
    return int(row[0])


async def test_commit_fault_leaves_no_partial_rows(
    kit: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = await kit.open(tmp_path / "protoneo.db", kit.scripted())
    spec = kit.with_source(kit.spec(kit.INDEPENDENT, max_concurrency=1), h.source_id)
    run = await h.svc.create(spec, app="generic")
    artifacts_before = await _count(h.store, "artifacts")

    async def fault(*args: Any, **kwargs: Any) -> None:
        # Runs after the artifacts, the turn row and the ledger rows were written.
        raise RuntimeError("injected commit fault")

    monkeypatch.setattr(h.store.runs, "update_usage", fault)
    row = await h.svc.run_until_done(run.run_id)

    assert row.status == "failed" and "injected commit fault" in (row.error or "")
    assert row.usage == {}
    assert await h.store.ledger.read(run.run_id) == []
    assert await _count(h.store, "artifacts") == artifacts_before
    turns = await h.store.turns.list_for_run(run.run_id)
    assert all(t.status in ("pending", "running") for t in turns)
    assert all(t.prompt_artifact is None and t.output is None for t in turns)
    types = {e.type for e in await h.store.events.read_after(run.run_id)}
    assert not types & {"turn_accepted", "turn_failed", "ledger_appended"}
    await h.close()
