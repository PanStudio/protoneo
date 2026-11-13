"""Gateways for runs and steps."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from protoneo.core.canonical import canonical_json
from protoneo.store.db import Database, Tx
from protoneo.store.gateways.rows import (
    RunRow,
    StepRow,
    filters,
    from_db,
    insert_sql,
    to_db,
    update_row,
)

__all__ = ["RunGateway", "StepGateway"]


class RunGateway:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def insert(self, tx: Tx, row: RunRow) -> RunRow:
        await tx.execute(insert_sql(RunRow), to_db(row))
        return row

    async def get(self, run_id: str) -> RunRow | None:
        raw = await self._db.fetchone("SELECT * FROM runs WHERE run_id = ?", (run_id,))
        return None if raw is None else from_db(RunRow, raw)

    def _decode_runs(self, rows: Sequence[Any]) -> list[RunRow]:
        spec_by_hash: dict[str, dict[str, Any]] = {}
        out: list[RunRow] = []
        for r in rows:
            sh = str(r["spec_hash"])
            if sh not in spec_by_hash:
                spec_by_hash[sh] = json.loads(r["spec"])
            out.append(RunRow(
                run_id=r["run_id"], workspace_id=r["workspace_id"], app=r["app"],
                spec=spec_by_hash[sh], spec_hash=sh, status=r["status"],
                stop_reason=r["stop_reason"], error=r["error"],
                parent_run_id=r["parent_run_id"], ensemble_id=r["ensemble_id"],
                usage=json.loads(r["usage"]) if r["usage"] else {},
                created_at=r["created_at"], started_at=r["started_at"],
                finished_at=r["finished_at"],
            ))
        return out

    async def get_many(self, run_ids: Sequence[str]) -> dict[str, RunRow]:
        """Runs keyed by ``run_id`` for a batch of IDs."""
        unique = list(dict.fromkeys(run_ids))
        if not unique:
            return {}
        marks = ", ".join("?" for _ in unique)
        rows = await self._db.fetchall(f"SELECT * FROM runs WHERE run_id IN ({marks})", unique)
        return {row.run_id: row for row in self._decode_runs(rows)}

    async def list_for_ensemble(self, ensemble_id: str) -> list[RunRow]:
        """The ensemble's runs in creation order."""
        rows = await self._db.fetchall(
            "SELECT * FROM runs WHERE ensemble_id = ? ORDER BY created_at, run_id", (ensemble_id,)
        )
        return self._decode_runs(rows)

    async def list(
        self,
        *,
        workspace_id: str | None = None,
        app: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[RunRow]:
        """Runs matching every given filter, newest first."""
        where, params = filters(workspace_id=workspace_id, app=app, status=status)
        rows = await self._db.fetchall(
            f"SELECT * FROM runs{where} ORDER BY created_at DESC, run_id DESC LIMIT ?",
            [*params, limit],
        )
        return self._decode_runs(rows)

    async def update_status(
        self,
        tx: Tx,
        run_id: str,
        status: str,
        *,
        stop_reason: str | None = None,
        error: str | None = None,
        started_at: str | None = None,
        finished_at: str | None = None,
    ) -> None:
        """Set ``status``. Each other field is written only when it is not ``None``."""
        extra = {
            "stop_reason": stop_reason,
            "error": error,
            "started_at": started_at,
            "finished_at": finished_at,
        }
        sets: dict[str, Any] = {"status": status}
        sets.update({k: v for k, v in extra.items() if v is not None})
        await update_row(tx, "runs", sets, "run_id = ?", [run_id])

    async def update_usage(self, tx: Tx, run_id: str, usage: dict[str, Any]) -> None:
        await update_row(tx, "runs", {"usage": canonical_json(usage)}, "run_id = ?", [run_id])


class StepGateway:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def insert(self, tx: Tx, row: StepRow) -> StepRow:
        await tx.execute(insert_sql(StepRow), to_db(row))
        return row

    async def get(self, run_id: str, step_index: int) -> StepRow | None:
        raw = await self._db.fetchone(
            "SELECT * FROM steps WHERE run_id = ? AND step_index = ?", (run_id, step_index)
        )
        return None if raw is None else from_db(StepRow, raw)

    async def list_for_run(self, run_id: str) -> list[StepRow]:
        rows = await self._db.fetchall(
            "SELECT * FROM steps WHERE run_id = ? ORDER BY step_index", (run_id,)
        )
        return [from_db(StepRow, r) for r in rows]

    async def update_status(
        self, tx: Tx, run_id: str, step_index: int, status: str, *, finished_at: str | None = None
    ) -> None:
        sets: dict[str, Any] = {"status": status}
        if finished_at is not None:
            sets["finished_at"] = finished_at
        await update_row(tx, "steps", sets, "run_id = ? AND step_index = ?", [run_id, step_index])
