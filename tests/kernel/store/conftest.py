from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from protoneo.core.clock import now_iso
from protoneo.store import RunRow, Store


@pytest.fixture
async def store(tmp_path: Path) -> AsyncIterator[Store]:
    s = await Store.open(tmp_path / "data" / "protoneo.db")
    try:
        yield s
    finally:
        await s.close()


@pytest.fixture
async def run_id(store: Store) -> str:
    """A committed run row that ledger, turn and event rows can reference."""
    row = RunRow(
        run_id="run_a",
        app="decision",
        spec={"seed": 1},
        spec_hash="h",
        status="created",
        created_at=now_iso(),
    )
    async with store.tx() as tx:
        await store.runs.insert(tx, row)
    return row.run_id
