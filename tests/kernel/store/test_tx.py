"""A failing transaction rolls back turn, ledger and artifact rows together (groundwork for I-4)."""

from __future__ import annotations

import asyncio
import threading

import pytest

from protoneo.core.clock import now_iso
from protoneo.core.errors import NotFound
from protoneo.store import LedgerRow, Store, TurnRow
from protoneo.store.artifacts import INLINE_LIMIT


class _Boom(Exception):
    pass


def _turn(run_id: str, status: str = "pending") -> TurnRow:
    return TurnRow(
        run_id=run_id,
        turn_id="t1",
        participant_id="p1",
        kind="assess",
        phase="assess",
        round=0,
        status=status,
        created_at=now_iso(),
    )


async def test_exception_rolls_back_everything(store: Store, run_id: str) -> None:
    small, large = b"prompt", b"x" * (INLINE_LIMIT + 1)
    with pytest.raises(_Boom):
        async with store.tx() as tx:
            prompt = await store.artifacts.put(tx, small, "text/plain")
            big = await store.artifacts.put(tx, large, "application/octet-stream")
            await store.turns.upsert(tx, _turn(run_id, "accepted"))
            await store.ledger.append(
                tx, run_id, [LedgerRow(speaker="p1", kind="claim", verification="uncited")]
            )
            raise _Boom
    assert await store.turns.get(run_id, "t1") is None
    assert await store.ledger.read(run_id) == []
    for artifact_id in (prompt, big):
        with pytest.raises(NotFound):
            await store.artifacts.get(artifact_id)


async def test_commit_is_visible_to_readers(store: Store, run_id: str) -> None:
    large = b"y" * (INLINE_LIMIT * 2)
    async with store.tx() as tx:
        big = await store.artifacts.put(tx, large, "application/octet-stream")
        await store.turns.insert(tx, _turn(run_id))
        await store.turns.upsert(tx, _turn(run_id, "accepted"))
    assert await store.artifacts.get(big) == large
    turn = await store.turns.get(run_id, "t1")
    assert turn is not None and turn.status == "accepted"


async def test_concurrent_reads_share_one_reader_thread(store: Store) -> None:
    # Many reader threads convoy on the GIL, so concurrent reads queue on one thread.
    names = await asyncio.gather(
        *(store.db.read(lambda _: threading.current_thread().name) for _ in range(8))
    )
    assert set(names) == {"store-reader_0"}
