"""Job queue gateway with leases (§12.1).

``lease`` claims the oldest queued job with a single ``UPDATE … RETURNING``
inside the caller's ``BEGIN IMMEDIATE`` transaction, so two workers, in one
process or in several, never lease the same job. Lease times come from the
kernel clock and are compared as ISO-8601 UTC text, which sorts correctly.
"""

from __future__ import annotations

from datetime import timedelta

from protoneo.core.clock import now, now_iso, to_iso
from protoneo.core.ids import new_id
from protoneo.store.db import Database, Tx
from protoneo.store.gateways.rows import JobRow, from_db, insert_sql, to_db

__all__ = ["JobGateway"]


def _until(ttl_seconds: float) -> str:
    return to_iso(now() + timedelta(seconds=ttl_seconds))


class JobGateway:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def enqueue(self, tx: Tx, kind: str, ref_id: str) -> JobRow:
        stamp = now_iso()
        row = JobRow(
            job_id=new_id("job"),
            kind=kind,
            ref_id=ref_id,
            status="queued",
            created_at=stamp,
            updated_at=stamp,
        )
        await tx.execute(insert_sql(JobRow), to_db(row))
        return row

    async def get(self, job_id: str) -> JobRow | None:
        raw = await self._db.fetchone("SELECT * FROM jobs WHERE job_id = ?", (job_id,))
        return None if raw is None else from_db(JobRow, raw)

    async def lease(
        self, tx: Tx, owner: str, ttl_seconds: float, *, kinds: list[str] | None = None
    ) -> JobRow | None:
        """Lease the oldest queued job (optionally of ``kinds``) to ``owner``."""
        kind_clause, kind_params = "", []
        if kinds:
            kind_clause = f" AND kind IN ({', '.join('?' for _ in kinds)})"
            kind_params = list(kinds)
        raw = await tx.fetchone(
            "UPDATE jobs SET status = 'leased', lease_owner = ?, lease_until = ?, "
            "attempts = attempts + 1, updated_at = ? "
            "WHERE status = 'queued' AND job_id = ("
            f"SELECT job_id FROM jobs WHERE status = 'queued'{kind_clause} "
            "ORDER BY created_at, job_id LIMIT 1) RETURNING *",
            [owner, _until(ttl_seconds), now_iso(), *kind_params],
        )
        return None if raw is None else from_db(JobRow, raw)

    async def heartbeat(self, tx: Tx, job_id: str, owner: str, ttl_seconds: float) -> bool:
        """Extend ``owner``'s lease. False if the job is no longer leased to ``owner``."""
        count = await tx.execute(
            "UPDATE jobs SET lease_until = ?, updated_at = ? "
            "WHERE job_id = ? AND status = 'leased' AND lease_owner = ?",
            (_until(ttl_seconds), now_iso(), job_id, owner),
        )
        return count == 1

    async def complete(self, tx: Tx, job_id: str, owner: str) -> bool:
        return await self._finish(tx, job_id, owner, "done", None)

    async def fail(self, tx: Tx, job_id: str, owner: str, error: str) -> bool:
        return await self._finish(tx, job_id, owner, "failed", error)

    async def requeue_expired(self, tx: Tx) -> list[str]:
        """Return leased jobs whose lease has passed to the queue. Returns their ids."""
        rows = await tx.fetchall(
            "UPDATE jobs SET status = 'queued', lease_owner = NULL, lease_until = NULL, "
            "updated_at = ? WHERE status = 'leased' AND lease_until < ? RETURNING job_id",
            (now_iso(), now_iso()),
        )
        return sorted(r["job_id"] for r in rows)

    async def _finish(
        self, tx: Tx, job_id: str, owner: str, status: str, error: str | None
    ) -> bool:
        count = await tx.execute(
            "UPDATE jobs SET status = ?, error = ?, lease_owner = NULL, lease_until = NULL, "
            "updated_at = ? WHERE job_id = ? AND status = 'leased' AND lease_owner = ?",
            (status, error, now_iso(), job_id, owner),
        )
        return count == 1
