"""Reading tables migrate in their own scope; exchanges number themselves and finish once."""

from __future__ import annotations

from pathlib import Path

from protoneo.core.clock import now_iso
from protoneo.store import (
    READING_SCOPE,
    ConversationRow,
    ExchangeRow,
    NoteRow,
    SourceRow,
    Store,
)


async def _source(store: Store) -> str:
    row = SourceRow(
        source_id="src_r", kind="text", title="t", mime="text/plain", content_hash="c",
        parser="text", parser_version="1", parse_options_hash="o", created_at=now_iso(),
    )  # fmt: skip
    async with store.tx() as tx:
        await store.sources.insert(tx, row)
    return row.source_id


async def test_reading_scope_is_separate_and_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "protoneo.db"
    first = await Store.open(path)
    await first.close()
    again = await Store.open(path)
    try:
        assert await again.migrate() == []
        rows = await again.db.fetchall(
            "SELECT version FROM schema_migrations WHERE scope = ?", (READING_SCOPE,)
        )
        assert [r[0] for r in rows] == [1]
    finally:
        await again.close()


async def test_exchanges_and_cascade(store: Store) -> None:
    source_id = await _source(store)
    stamp = now_iso()
    conversation = ConversationRow(
        conversation_id="cnv_a", source_id=source_id, title="", created_at=stamp,
        updated_at=stamp,
    )  # fmt: skip
    note = NoteRow(
        note_id="note_a", source_id=source_id, anchor={"span_ids": []}, body="b",
        created_at=stamp, updated_at=stamp,
    )  # fmt: skip
    async with store.tx() as tx:
        await store.reading.insert_conversation(tx, conversation)
        await store.reading.insert_note(tx, note)
        for n in range(2):
            row = ExchangeRow(
                exchange_id=f"xch_{n}", conversation_id="cnv_a", question="q",
                anchor={"span_ids": []}, status="answering", created_at=stamp,
            )  # fmt: skip
            assert (await store.reading.insert_exchange(tx, row)).seq == n

    done = ExchangeRow(
        exchange_id="xch_0", conversation_id="cnv_a", question="q", anchor={},
        status="complete", answer={"paragraphs": []}, created_at=stamp,
        completed_at=now_iso(),
    )  # fmt: skip
    async with store.tx() as tx:
        assert await store.reading.finish_exchange(tx, done)
        assert not await store.reading.finish_exchange(tx, done)
    stored = await store.reading.exchange("xch_0")
    assert stored is not None and stored.status == "complete"
    assert stored.answer == {"paragraphs": []}
    listed = await store.reading.conversation("cnv_a")
    assert listed is not None and listed.exchange_count == 2

    async with store.tx() as tx:
        await tx.execute("DELETE FROM sources WHERE source_id = ?", (source_id,))
    assert await store.reading.conversation("cnv_a") is None
    assert await store.reading.exchanges("cnv_a") == []
    assert await store.reading.note("note_a") is None
