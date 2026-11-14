"""Gateways for the append-only ledger (I-3) and the durable event stream.

Neither gateway offers update or delete. The ledger table also carries triggers
that abort any UPDATE or DELETE, so raw SQL cannot rewrite history either.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from protoneo.core.clock import now_iso
from protoneo.store.db import Database, Tx
from protoneo.store.gateways.rows import EventRow, LedgerRow, from_db, insert_sql, to_db

__all__ = ["EventGateway", "LedgerGateway"]


class LedgerGateway:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def append(self, tx: Tx, run_id: str, rows: list[LedgerRow]) -> list[LedgerRow]:
        """Append ``rows`` to ``run_id`` in order.

        Assigns contiguous ``seq`` values after the current maximum and
        ``event_id = f"e{seq}"``, sets ``run_id``, and fills an empty
        ``created_at``. Returns the stored rows.
        """
        if not rows:
            return []
        start = await self.max_seq_in_tx(tx, run_id)
        stamp = now_iso()
        stored = [
            replace(
                row,
                run_id=run_id,
                seq=start + i,
                event_id=f"e{start + i}",
                created_at=row.created_at or stamp,
            )
            for i, row in enumerate(rows, start=1)
        ]
        await tx.executemany(insert_sql(LedgerRow), [to_db(r) for r in stored])
        return stored

    async def read(
        self, run_id: str, *, after_seq: int = 0, upto_seq: int | None = None
    ) -> list[LedgerRow]:
        """Events with ``after_seq < seq <= upto_seq`` in sequence order."""
        upper = upto_seq if upto_seq is not None else 2**62
        rows = await self._db.fetchall(
            "SELECT * FROM ledger WHERE run_id = ? AND seq > ? AND seq <= ? ORDER BY seq",
            (run_id, after_seq, upper),
        )
        return [from_db(LedgerRow, r) for r in rows]

    async def read_many(
        self, run_ids: Sequence[str], *, compact: bool = False
    ) -> dict[str, list[LedgerRow]]:
        """Ledger rows for ``run_ids`` in sequence order; ``compact`` omits prose and citations."""
        unique = list(dict.fromkeys(run_ids))
        if not unique:
            return {}
        marks = ", ".join("?" for _ in unique)
        cols = (
            "run_id, seq, event_id, turn_id, speaker, kind, criterion_id, targets, "
            "addressed_to, value, confidence, verification, tags, ext, created_at"
            if compact
            else "*"
        )
        rows = await self._db.fetchall(
            f"SELECT {cols} FROM ledger WHERE run_id IN ({marks}) ORDER BY run_id, seq", unique
        )
        out: dict[str, list[LedgerRow]] = {rid: [] for rid in unique}
        for r in rows:
            out.setdefault(str(r["run_id"]), []).append(from_db(LedgerRow, r))
        return out

    async def read_after_many(self, after: Mapping[str, int]) -> dict[str, list[LedgerRow]]:
        """Per run in ``after``, the rows with ``seq`` above its mark, in sequence order."""
        if not after:
            return {}
        pairs = ", ".join("(?, ?)" for _ in after)
        params = [v for rid, seq in after.items() for v in (rid, seq)]
        rows = await self._db.fetchall(
            f"WITH marks(run_id, after) AS (VALUES {pairs}) "
            "SELECT l.* FROM marks m JOIN ledger l ON l.run_id = m.run_id AND l.seq > m.after "
            "ORDER BY l.run_id, l.seq",
            params,
        )
        out: dict[str, list[LedgerRow]] = {rid: [] for rid in after}
        for r in rows:
            out[str(r["run_id"])].append(from_db(LedgerRow, r))
        return out

    async def max_seq(self, run_id: str) -> int:
        raw = await self._db.fetchone(
            "SELECT COALESCE(MAX(seq), 0) FROM ledger WHERE run_id = ?", (run_id,)
        )
        return int(raw[0]) if raw is not None else 0

    async def max_seq_in_tx(self, tx: Tx, run_id: str) -> int:
        """The maximum seq as seen by ``tx``, including its own appends."""
        raw = await tx.fetchone(
            "SELECT COALESCE(MAX(seq), 0) FROM ledger WHERE run_id = ?", (run_id,)
        )
        return int(raw[0]) if raw is not None else 0


class EventGateway:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def append(self, tx: Tx, run_id: str, type: str, data: dict[str, Any]) -> EventRow:
        """Append one durable event with the next per-run ``seq``."""
        raw = await tx.fetchone(
            "SELECT COALESCE(MAX(seq), 0) FROM events WHERE run_id = ?", (run_id,)
        )
        seq = (int(raw[0]) if raw is not None else 0) + 1
        row = EventRow(run_id=run_id, seq=seq, type=type, data=data, created_at=now_iso())
        await tx.execute(insert_sql(EventRow), to_db(row))
        return row

    async def read_after(
        self, run_id: str, after_seq: int = 0, *, limit: int | None = None
    ) -> list[EventRow]:
        rows = await self._db.fetchall(
            "SELECT * FROM events WHERE run_id = ? AND seq > ? ORDER BY seq LIMIT ?",
            (run_id, after_seq, -1 if limit is None else limit),
        )
        return [from_db(EventRow, r) for r in rows]
