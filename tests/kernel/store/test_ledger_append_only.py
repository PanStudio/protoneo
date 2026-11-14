"""I-3: the ledger is append-only, at the gateway and at the SQL level."""

from __future__ import annotations

import sqlite3
import time
from dataclasses import replace

import pytest

from protoneo.store import LedgerRow, Store
from protoneo.store.gateways import LedgerGateway


def _row(text: str) -> LedgerRow:
    return LedgerRow(speaker="p1", kind="claim", text=text, verification="uncited")


def test_gateway_has_no_mutators() -> None:
    public = {name for name in dir(LedgerGateway) if not name.startswith("_")}
    assert public == {"append", "read", "read_many", "read_after_many", "max_seq", "max_seq_in_tx"}


async def test_read_after_many_reads_past_each_runs_mark(store: Store, run_id: str) -> None:
    other = replace(await store.runs.get(run_id), run_id="run_b")  # type: ignore[type-var]
    async with store.tx() as tx:
        await store.runs.insert(tx, other)
        await store.ledger.append(tx, run_id, [_row("a"), _row("b"), _row("c")])
        await store.ledger.append(tx, "run_b", [_row("x")])
    got = await store.ledger.read_after_many({run_id: 1, "run_b": 0, "run_none": 0})
    assert {k: [r.text for r in v] for k, v in got.items()} == {
        run_id: ["b", "c"],
        "run_b": ["x"],
        "run_none": [],
    }


async def test_append_assigns_contiguous_seq(store: Store, run_id: str) -> None:
    async with store.tx() as tx:
        first = await store.ledger.append(tx, run_id, [_row("a"), _row("b")])
    async with store.tx() as tx:
        second = await store.ledger.append(tx, run_id, [_row("c")])
    assert [(r.seq, r.event_id) for r in first + second] == [(1, "e1"), (2, "e2"), (3, "e3")]
    read = await store.ledger.read(run_id, after_seq=1, upto_seq=2)
    assert [r.text for r in read] == ["b"]
    assert await store.ledger.max_seq(run_id) == 3


@pytest.mark.parametrize(
    "sql", ["UPDATE ledger SET text = 'rewritten'", "DELETE FROM ledger WHERE seq = 1"]
)
async def test_raw_mutation_is_rejected_by_trigger(store: Store, run_id: str, sql: str) -> None:
    async with store.tx() as tx:
        await store.ledger.append(tx, run_id, [_row("original")])
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        async with store.tx() as tx:
            await tx.execute(sql)
    assert [r.text for r in await store.ledger.read(run_id)] == ["original"]


async def test_append_10k_rows_in_one_tx_is_fast(store: Store, run_id: str) -> None:
    rows = [_row(f"claim {i}") for i in range(10_000)]
    start = time.perf_counter()
    async with store.tx() as tx:
        await store.ledger.append(tx, run_id, rows)
    assert time.perf_counter() - start < 1.0
    assert await store.ledger.max_seq(run_id) == 10_000
