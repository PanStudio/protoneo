"""Gateways for report revisions, ensembles and the LLM response cache."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from protoneo.core.canonical import canonical_json
from protoneo.core.clock import now_iso
from protoneo.core.ids import new_id
from protoneo.store.db import Database, Tx
from protoneo.store.gateways.rows import (
    CacheRow,
    EnsembleRow,
    ReportRow,
    from_db,
    insert_sql,
    to_db,
    update_row,
)

__all__ = ["CacheGateway", "EnsembleGateway", "ReportGateway"]

_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class ReportGateway:
    """Reports are immutable revisions. An edit or a rebuild inserts the next revision."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def insert_revision(
        self,
        tx: Tx,
        *,
        run_id: str,
        template_id: str,
        status: str,
        body: str,
        structured: dict[str, Any],
        protected_fields: list[str] | None = None,
        edited_by: str | None = None,
    ) -> ReportRow:
        """Insert revision ``max + 1`` for ``(run_id, template_id)``, starting at 1."""
        raw = await tx.fetchone(
            "SELECT COALESCE(MAX(revision), 0) FROM reports WHERE run_id = ? AND template_id = ?",
            (run_id, template_id),
        )
        row = ReportRow(
            report_id=new_id("rep"),
            run_id=run_id,
            template_id=template_id,
            revision=(int(raw[0]) if raw is not None else 0) + 1,
            status=status,
            body=body,
            structured=structured,
            protected_fields=list(protected_fields or []),
            edited_by=edited_by,
            created_at=now_iso(),
        )
        await tx.execute(insert_sql(ReportRow), to_db(row))
        return row

    async def get(self, report_id: str) -> ReportRow | None:
        raw = await self._db.fetchone("SELECT * FROM reports WHERE report_id = ?", (report_id,))
        return None if raw is None else from_db(ReportRow, raw)

    async def latest(self, run_id: str, template_id: str) -> ReportRow | None:
        raw = await self._db.fetchone(
            "SELECT * FROM reports WHERE run_id = ? AND template_id = ? "
            "ORDER BY revision DESC LIMIT 1",
            (run_id, template_id),
        )
        return None if raw is None else from_db(ReportRow, raw)

    async def revisions(self, run_id: str, template_id: str) -> list[ReportRow]:
        rows = await self._db.fetchall(
            "SELECT * FROM reports WHERE run_id = ? AND template_id = ? ORDER BY revision",
            (run_id, template_id),
        )
        return [from_db(ReportRow, r) for r in rows]

    async def latest_with_status(self, status: str) -> list[ReportRow]:
        """The latest revision of every (run, template) whose status is ``status``."""
        rows = await self._db.fetchall(
            "SELECT r.* FROM reports r JOIN (SELECT run_id, template_id, MAX(revision) AS top "
            "FROM reports GROUP BY run_id, template_id) m "
            "ON r.run_id = m.run_id AND r.template_id = m.template_id AND r.revision = m.top "
            "WHERE r.status = ? ORDER BY r.run_id, r.template_id",
            (status,),
        )
        return [from_db(ReportRow, r) for r in rows]

    async def latest_for_run(self, run_id: str) -> list[ReportRow]:
        """The latest revision of every template reported on ``run_id``, by template."""
        rows = await self._db.fetchall(
            "SELECT r.* FROM reports r JOIN (SELECT template_id, MAX(revision) AS top "
            "FROM reports WHERE run_id = ? GROUP BY template_id) m "
            "ON r.template_id = m.template_id AND r.revision = m.top "
            "WHERE r.run_id = ? ORDER BY r.template_id",
            (run_id, run_id),
        )
        return [from_db(ReportRow, r) for r in rows]

    async def latest_for_runs(
        self,
        run_ids: Sequence[str],
        *,
        include_body: bool = False,
        structured_keys: Sequence[str] | None = None,
    ) -> dict[tuple[str, str], ReportRow]:
        """Latest revision per ``(run_id, template_id)`` across ``run_ids``.

        ``structured_keys`` keeps only those top-level keys of ``structured`` (a key a
        report lacks reads as ``None``), so a list need not decode every report whole.
        """
        unique = list(dict.fromkeys(run_ids))
        if not unique:
            return {}
        marks = ", ".join("?" for _ in unique)
        body_col = "r.body" if include_body else "'' AS body"
        picked: list[str] = []
        structured_col = "r.structured"
        if structured_keys is not None:
            for key in structured_keys:
                if not _KEY.match(key):
                    raise ValueError(f"not a structured key: {key!r}")
                picked += [key, f"$.{key}"]
            pairs = ", ".join("?, json_extract(r.structured, ?)" for _ in structured_keys)
            structured_col = f"json_object({pairs}) AS structured"
        cols = (
            f"r.report_id, r.run_id, r.template_id, r.revision, r.status, {body_col}, "
            f"{structured_col}, r.protected_fields, r.edited_by, r.created_at"
        )
        rows = await self._db.fetchall(
            f"SELECT {cols} FROM reports r JOIN (SELECT run_id, template_id, MAX(revision) AS top "
            f"FROM reports WHERE run_id IN ({marks}) GROUP BY run_id, template_id) m "
            "ON r.run_id = m.run_id AND r.template_id = m.template_id AND r.revision = m.top",
            [*picked, *unique],
        )
        return {(str(r["run_id"]), str(r["template_id"])): from_db(ReportRow, r) for r in rows}


class EnsembleGateway:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def insert(self, tx: Tx, row: EnsembleRow) -> EnsembleRow:
        await tx.execute(insert_sql(EnsembleRow), to_db(row))
        return row

    async def get(self, ensemble_id: str) -> EnsembleRow | None:
        raw = await self._db.fetchone(
            "SELECT * FROM ensembles WHERE ensemble_id = ?", (ensemble_id,)
        )
        return None if raw is None else from_db(EnsembleRow, raw)

    async def update(
        self,
        tx: Tx,
        ensemble_id: str,
        status: str,
        *,
        result: Any = None,
        finished_at: str | None = None,
    ) -> None:
        """Set ``status``; ``result`` and ``finished_at`` are written when not ``None``."""
        sets: dict[str, Any] = {"status": status}
        if result is not None:
            sets["result"] = canonical_json(result)
        if finished_at is not None:
            sets["finished_at"] = finished_at
        await update_row(tx, "ensembles", sets, "ensemble_id = ?", [ensemble_id])


class CacheGateway:
    """LLM response cache. The first response stored under a key wins."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def get(self, cache_key: str) -> CacheRow | None:
        raw = await self._db.fetchone("SELECT * FROM llm_cache WHERE cache_key = ?", (cache_key,))
        return None if raw is None else from_db(CacheRow, raw)

    async def rows(
        self, *, run_id: str | None = None, source_id: str | None = None
    ) -> list[CacheRow]:
        """Rows in key order: every row, or those whose request is tagged with
        ``run_id`` or with ``source_id``."""
        wanted = {k: v for k, v in (("run_id", run_id), ("source_id", source_id)) if v is not None}
        where = " OR ".join(f"json_extract(request, '$.tags.{k}') = ?" for k in wanted)
        raw = await self._db.fetchall(
            f"SELECT * FROM llm_cache {'WHERE ' + where if where else ''} ORDER BY cache_key",
            tuple(wanted.values()),
        )
        return [from_db(CacheRow, r) for r in raw]

    async def put(self, tx: Tx, row: CacheRow) -> bool:
        """Store ``row`` unless the key exists. True if stored."""
        count = await tx.execute(insert_sql(CacheRow, "INSERT OR IGNORE"), to_db(row))
        return count == 1

    async def upsert(self, tx: Tx, row: CacheRow) -> None:
        """Store ``row``, replacing any response already held under its key."""
        await tx.execute(insert_sql(CacheRow, "INSERT OR REPLACE"), to_db(row))
