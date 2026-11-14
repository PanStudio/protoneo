"""Notes, conversations and their exchanges (D-40), in the ``kernel.reading`` scope.

Rows hold plain values; ``anchor`` and ``answer`` are JSON columns that the
reading service converts to its models. An exchange's ``seq`` is assigned
inside the inserting transaction, so concurrent writers cannot collide.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from protoneo.store.db import Database, Tx
from protoneo.store.gateways.rows import Row, from_db, insert_sql, to_db

__all__ = ["ConversationRow", "ExchangeRow", "NoteRow", "ReadingGateway"]


@dataclass(kw_only=True)
class NoteRow(Row):
    table: ClassVar[str] = "notes"
    json_fields: ClassVar[frozenset[str]] = frozenset({"anchor"})
    note_id: str
    source_id: str
    anchor: Any
    body: str
    created_at: str
    updated_at: str


@dataclass(kw_only=True)
class ConversationRow(Row):
    table: ClassVar[str] = "conversations"
    conversation_id: str
    source_id: str
    run_id: str | None = None
    title: str
    created_at: str
    updated_at: str
    exchange_count: int = 0


@dataclass(kw_only=True)
class ExchangeRow(Row):
    table: ClassVar[str] = "conversation_exchanges"
    json_fields: ClassVar[frozenset[str]] = frozenset({"anchor", "answer"})
    exchange_id: str
    conversation_id: str
    seq: int = 0
    question: str
    anchor: Any
    status: str
    answer: Any = None
    error: str | None = None
    model: str | None = None
    latency_ms: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    created_at: str
    completed_at: str | None = None


_CONVERSATION_SELECT = (
    "SELECT c.*, (SELECT COUNT(*) FROM conversation_exchanges e "
    "WHERE e.conversation_id = c.conversation_id) AS exchange_count FROM conversations c "
)
_FINISH_COLUMNS = (
    "status", "answer", "error", "model", "latency_ms", "prompt_tokens",
    "completion_tokens", "completed_at",
)  # fmt: skip


class ReadingGateway:
    def __init__(self, db: Database) -> None:
        self._db = db

    # Notes

    async def insert_note(self, tx: Tx, row: NoteRow) -> None:
        await tx.execute(insert_sql(NoteRow), to_db(row))

    async def note(self, note_id: str) -> NoteRow | None:
        raw = await self._db.fetchone("SELECT * FROM notes WHERE note_id = ?", (note_id,))
        return None if raw is None else from_db(NoteRow, raw)

    async def notes(self, source_id: str, limit: int, offset: int = 0) -> list[NoteRow]:
        rows = await self._db.fetchall(
            "SELECT * FROM notes WHERE source_id = ? ORDER BY created_at, note_id LIMIT ? OFFSET ?",
            (source_id, limit, offset),
        )
        return [from_db(NoteRow, r) for r in rows]

    async def update_note(self, tx: Tx, note_id: str, body: str, updated_at: str) -> bool:
        count = await tx.execute(
            "UPDATE notes SET body = ?, updated_at = ? WHERE note_id = ?",
            (body, updated_at, note_id),
        )
        return count == 1

    async def delete_note(self, tx: Tx, note_id: str) -> bool:
        return await tx.execute("DELETE FROM notes WHERE note_id = ?", (note_id,)) == 1

    # Conversations

    async def insert_conversation(self, tx: Tx, row: ConversationRow) -> None:
        values = to_db(row)
        values.pop("exchange_count")
        names = ", ".join(values)
        marks = ", ".join(":" + n for n in values)
        await tx.execute(f"INSERT INTO conversations ({names}) VALUES ({marks})", values)

    async def conversation(self, conversation_id: str) -> ConversationRow | None:
        raw = await self._db.fetchone(
            _CONVERSATION_SELECT + "WHERE c.conversation_id = ?", (conversation_id,)
        )
        return None if raw is None else from_db(ConversationRow, raw)

    async def conversations(
        self, source_id: str, limit: int, offset: int = 0
    ) -> list[ConversationRow]:
        rows = await self._db.fetchall(
            _CONVERSATION_SELECT + "WHERE c.source_id = ? "
            "ORDER BY c.updated_at DESC, c.conversation_id DESC LIMIT ? OFFSET ?",
            (source_id, limit, offset),
        )
        return [from_db(ConversationRow, r) for r in rows]

    async def latest_conversation(
        self, source_id: str, title: str, run_id: str | None
    ) -> ConversationRow | None:
        raw = await self._db.fetchone(
            _CONVERSATION_SELECT + "WHERE c.source_id = ? AND c.title = ? AND c.run_id IS ? "
            "ORDER BY c.updated_at DESC, c.conversation_id DESC LIMIT 1",
            (source_id, title, run_id),
        )
        return None if raw is None else from_db(ConversationRow, raw)

    async def delete_conversation(self, tx: Tx, conversation_id: str) -> bool:
        count = await tx.execute(
            "DELETE FROM conversations WHERE conversation_id = ?", (conversation_id,)
        )
        return count == 1

    async def name_conversation(self, tx: Tx, conversation_id: str, title: str) -> bool:
        """Set the title of a conversation that has none; false when it already has one."""
        count = await tx.execute(
            "UPDATE conversations SET title = ? WHERE conversation_id = ? AND title = ''",
            (title, conversation_id),
        )
        return count == 1

    # Exchanges

    async def insert_exchange(self, tx: Tx, row: ExchangeRow) -> ExchangeRow:
        """Insert ``row`` as the conversation's next exchange; returns it with its ``seq``."""
        raw = await tx.fetchone(
            "SELECT COALESCE(MAX(seq) + 1, 0) AS next FROM conversation_exchanges "
            "WHERE conversation_id = ?",
            (row.conversation_id,),
        )
        row.seq = int(raw["next"]) if raw is not None else 0
        await tx.execute(insert_sql(ExchangeRow), to_db(row))
        await tx.execute(
            "UPDATE conversations SET updated_at = ? WHERE conversation_id = ?",
            (row.created_at, row.conversation_id),
        )
        return row

    async def finish_exchange(self, tx: Tx, row: ExchangeRow) -> bool:
        """Store the outcome columns of ``row``; false unless it was still ``answering``."""
        values = {k: v for k, v in to_db(row).items() if k in _FINISH_COLUMNS}
        sets = ", ".join(f"{k} = :{k}" for k in values)
        count = await tx.execute(
            f"UPDATE conversation_exchanges SET {sets} "
            "WHERE exchange_id = :exchange_id AND status = 'answering'",
            {**values, "exchange_id": row.exchange_id},
        )
        return count == 1

    async def exchange(self, exchange_id: str) -> ExchangeRow | None:
        raw = await self._db.fetchone(
            "SELECT * FROM conversation_exchanges WHERE exchange_id = ?", (exchange_id,)
        )
        return None if raw is None else from_db(ExchangeRow, raw)

    async def exchanges(self, conversation_id: str) -> list[ExchangeRow]:
        rows = await self._db.fetchall(
            "SELECT * FROM conversation_exchanges WHERE conversation_id = ? ORDER BY seq",
            (conversation_id,),
        )
        return [from_db(ExchangeRow, r) for r in rows]
