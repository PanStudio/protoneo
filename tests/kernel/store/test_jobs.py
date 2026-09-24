"""Job leases are exclusive, and expired leases return to the queue."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path

from protoneo.core.clock import fixed_clock
from protoneo.store import JobRow, Store


async def _lease(store: Store, owner: str) -> JobRow | None:
    async with store.tx() as tx:
        return await store.jobs.lease(tx, owner, ttl_seconds=30)


async def test_concurrent_leases_never_share_a_job(tmp_path: Path) -> None:
    path = tmp_path / "protoneo.db"
    first = await Store.open(path)
    second = await Store.open(path)  # a second writer connection, as another worker would have
    try:
        for i in range(100):
            async with first.tx() as tx:
                await first.jobs.enqueue(tx, "run", f"run_{i}")
            results = await asyncio.gather(
                _lease(first, "w1"), _lease(first, "w2"), _lease(second, "w3")
            )
            leased = [r for r in results if r is not None]
            assert len(leased) == 1
            assert leased[0].ref_id == f"run_{i}" and leased[0].attempts == 1
    finally:
        await first.close()
        await second.close()


async def test_expired_lease_is_requeued(store: Store) -> None:
    with fixed_clock() as clock:
        async with store.tx() as tx:
            job = await store.jobs.enqueue(tx, "run", "run_a")
            leased = await store.jobs.lease(tx, "w1", ttl_seconds=10)
        assert leased is not None and leased.job_id == job.job_id

        clock.advance(timedelta(seconds=5))
        async with store.tx() as tx:
            assert await store.jobs.requeue_expired(tx) == []
            assert await store.jobs.heartbeat(tx, job.job_id, "w1", ttl_seconds=10)

        clock.advance(timedelta(seconds=11))
        async with store.tx() as tx:
            assert await store.jobs.requeue_expired(tx) == [job.job_id]
            assert not await store.jobs.complete(tx, job.job_id, "w1")
            again = await store.jobs.lease(tx, "w2", ttl_seconds=10)
        assert again is not None and again.attempts == 2 and again.lease_owner == "w2"
        async with store.tx() as tx:
            assert await store.jobs.complete(tx, job.job_id, "w2")
        done = await store.jobs.get(job.job_id)
        assert done is not None and done.status == "done"
