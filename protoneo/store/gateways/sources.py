"""Gateways for sources and their spans, including FTS5 span search.

The ``spans_fts`` index is kept in sync by triggers on ``spans``. Search text is
never passed to FTS5 as query syntax: it is split into word tokens, each token
is quoted, and the tokens are joined with ``OR`` and ranked by bm25.
"""

from __future__ import annotations

import builtins
import re
from collections.abc import Sequence
from typing import Any

from protoneo.core.canonical import canonical_json
from protoneo.core.errors import Conflict
from protoneo.store.db import Database, Tx
from protoneo.store.gateways.rows import (
    SourceRow,
    SpanHit,
    SpanRow,
    columns,
    from_db,
    insert_sql,
    to_db,
    update_row,
)

__all__ = ["SourceGateway", "SpanGateway", "fts_query"]

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)
_MAX_TOKENS = 64


def fts_query(text: str) -> str:
    """A safe FTS5 query matching any word of ``text``. Empty if there are no words."""
    tokens: list[str] = []
    for tok in _TOKEN_RE.findall(text.lower()):
        if tok not in tokens:
            tokens.append(tok)
    return " OR ".join(f'"{t}"' for t in tokens[:_MAX_TOKENS])


_DERIVED_CACHES = frozenset({"aids_cache", "ai_text_cache"})

class SourceGateway:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def insert(self, tx: Tx, row: SourceRow) -> SourceRow:
        await tx.execute(insert_sql(SourceRow), to_db(row))
        return row

    async def get(self, source_id: str) -> SourceRow | None:
        raw = await self._db.fetchone("SELECT * FROM sources WHERE source_id = ?", (source_id,))
        return None if raw is None else from_db(SourceRow, raw)

    async def get_many(self, source_ids: Sequence[str]) -> dict[str, SourceRow]:
        """Sources keyed by ``source_id`` for a batch of IDs."""
        unique = builtins.list(dict.fromkeys(source_ids))
        if not unique:
            return {}
        marks = ", ".join("?" for _ in unique)
        rows = await self._db.fetchall(
            f"SELECT * FROM sources WHERE source_id IN ({marks})", unique
        )
        return {r["source_id"]: from_db(SourceRow, r) for r in rows}

    async def get_by_hash(
        self, workspace_id: str, content_hash: str, parse_options_hash: str
    ) -> SourceRow | None:
        raw = await self._db.fetchone(
            "SELECT * FROM sources WHERE workspace_id = ? AND content_hash = ? "
            "AND parse_options_hash = ?",
            (workspace_id, content_hash, parse_options_hash),
        )
        return None if raw is None else from_db(SourceRow, raw)

    async def list(self, workspace_id: str = "ws_local") -> list[SourceRow]:
        rows = await self._db.fetchall(
            "SELECT * FROM sources WHERE workspace_id = ? ORDER BY created_at, source_id",
            (workspace_id,),
        )
        return [from_db(SourceRow, r) for r in rows]

    async def update_status(
        self, tx: Tx, source_id: str, status: str, *, error: str | None = None
    ) -> None:
        """Set ``status`` and ``error`` (cleared when ``None``)."""
        sets = {"status": status, "error": error}
        await update_row(tx, "sources", sets, "source_id = ?", [source_id])

    async def update_meta(self, tx: Tx, source_id: str, meta: dict[str, Any]) -> None:
        sets = {"meta": canonical_json(meta)}
        await update_row(tx, "sources", sets, "source_id = ?", [source_id])

    async def update_title(self, tx: Tx, source_id: str, title: str) -> None:
        await update_row(tx, "sources", {"title": title}, "source_id = ?", [source_id])

    async def set_aids_cache(
        self, tx: Tx, source_id: str, key: str, artifact: str
    ) -> None:
        """Merge only the derived cache pointer, preserving concurrent metadata updates."""
        await self.set_derived_cache(tx, source_id, "aids_cache", key, artifact)

    async def set_derived_cache(
        self, tx: Tx, source_id: str, field: str, key: str, artifact: str
    ) -> None:
        """Point ``meta[field]`` at a derived artifact of a ready source, merging only it."""
        if field not in _DERIVED_CACHES:
            raise ValueError(f"unknown derived cache {field!r}")
        changed = await tx.execute(
            f"UPDATE sources SET meta = json_set(meta, '$.{field}', json(?)) "
            "WHERE source_id = ? AND status = 'ready'",
            (canonical_json({"key": key, "artifact": artifact}), source_id),
        )
        if changed != 1:
            raise Conflict(f"source {source_id} is no longer ready; {field} was not saved")

    async def set_markdown_artifact(self, tx: Tx, source_id: str, artifact_id: str) -> None:
        sets = {"markdown_artifact": artifact_id}
        await update_row(tx, "sources", sets, "source_id = ?", [source_id])


class SpanGateway:
    def __init__(self, db: Database) -> None:
        self._db = db
        self._cols = ", ".join(f"s.{c}" for c in columns(SpanRow))

    async def insert_many(self, tx: Tx, rows: list[SpanRow]) -> int:
        """Insert spans; the FTS index is updated by trigger in the same transaction."""
        await tx.executemany(insert_sql(SpanRow), [to_db(r) for r in rows])
        return len(rows)

    async def get(self, source_id: str, span_id: str) -> SpanRow | None:
        raw = await self._db.fetchone(
            "SELECT * FROM spans WHERE source_id = ? AND span_id = ?", (source_id, span_id)
        )
        return None if raw is None else from_db(SpanRow, raw)

    async def list(
        self, source_id: str, *, from_seq: int | None = None, to_seq: int | None = None
    ) -> list[SpanRow]:
        """Spans of ``source_id`` with ``from_seq <= seq <= to_seq``, in order."""
        low = from_seq if from_seq is not None else -(2**62)
        high = to_seq if to_seq is not None else 2**62
        rows = await self._db.fetchall(
            "SELECT * FROM spans WHERE source_id = ? AND seq BETWEEN ? AND ? ORDER BY seq",
            (source_id, low, high),
        )
        return [from_db(SpanRow, r) for r in rows]

    async def search(
        self, source_ids: builtins.list[str], query: str, k: int = 10
    ) -> builtins.list[SpanHit]:
        """Top ``k`` spans in ``source_ids`` for ``query`` by bm25. Never raises on syntax."""
        match = fts_query(query)
        if not match or not source_ids or k <= 0:
            return []
        marks = ", ".join("?" for _ in source_ids)
        rows = await self._db.fetchall(
            f"SELECT {self._cols}, bm25(spans_fts) AS rank FROM spans_fts "
            f"JOIN spans s ON s.rowid = spans_fts.rowid "
            f"WHERE spans_fts MATCH ? AND s.source_id IN ({marks}) "
            f"ORDER BY rank, s.source_id, s.seq LIMIT ?",
            [match, *source_ids, k],
        )
        return [SpanHit(span=from_db(SpanRow, r), score=-float(r["rank"])) for r in rows]
