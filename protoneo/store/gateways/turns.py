"""Gateway for turns. Turn ids are deterministic (I-6), so writes are keyed upserts."""

from __future__ import annotations

from collections.abc import Sequence

from protoneo.store.db import Database, Tx
from protoneo.store.gateways.rows import TurnRow, columns, from_db, insert_sql, to_db

__all__ = ["TurnGateway"]

_FIXED = ("run_id", "turn_id", "created_at")
_UPSERT = (
    insert_sql(TurnRow)
    + " ON CONFLICT (run_id, turn_id) DO UPDATE SET "
    + ", ".join(f"{c} = excluded.{c}" for c in columns(TurnRow) if c not in _FIXED)
)


class TurnGateway:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def insert(self, tx: Tx, row: TurnRow) -> bool:
        """Insert a turn unless one with the same id exists. True if inserted."""
        count = await tx.execute(insert_sql(TurnRow, "INSERT OR IGNORE"), to_db(row))
        return count == 1

    async def upsert(self, tx: Tx, row: TurnRow) -> TurnRow:
        """Write every column of ``row``, keeping the stored ``created_at``."""
        await tx.execute(_UPSERT, to_db(row))
        return row

    async def get(self, run_id: str, turn_id: str) -> TurnRow | None:
        raw = await self._db.fetchone(
            "SELECT * FROM turns WHERE run_id = ? AND turn_id = ?", (run_id, turn_id)
        )
        return None if raw is None else from_db(TurnRow, raw)

    async def get_in_tx(self, tx: Tx, run_id: str, turn_id: str) -> TurnRow | None:
        """Read a turn through the writer, seeing this transaction's own writes."""
        raw = await tx.fetchone(
            "SELECT * FROM turns WHERE run_id = ? AND turn_id = ?", (run_id, turn_id)
        )
        return None if raw is None else from_db(TurnRow, raw)

    async def list_for_run(self, run_id: str, *, step_index: int | None = None) -> list[TurnRow]:
        if step_index is None:
            rows = await self._db.fetchall(
                "SELECT * FROM turns WHERE run_id = ? ORDER BY step_index, created_at, turn_id",
                (run_id,),
            )
        else:
            rows = await self._db.fetchall(
                "SELECT * FROM turns WHERE run_id = ? AND step_index = ? "
                "ORDER BY created_at, turn_id",
                (run_id, step_index),
            )
        return [from_db(TurnRow, r) for r in rows]

    async def statuses_for_runs(
        self, run_ids: Sequence[str], *, participant_id: str, kind: str
    ) -> dict[str, set[str]]:
        """Distinct turn statuses per run for one participant and turn kind."""
        unique = list(dict.fromkeys(run_ids))
        if not unique:
            return {}
        marks = ", ".join("?" for _ in unique)
        rows = await self._db.fetchall(
            f"SELECT run_id, status FROM turns WHERE run_id IN ({marks}) "
            "AND participant_id = ? AND kind = ?",
            [*unique, participant_id, kind],
        )
        out: dict[str, set[str]] = {}
        for r in rows:
            out.setdefault(str(r["run_id"]), set()).add(str(r["status"]))
        return out
