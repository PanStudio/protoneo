"""Private notes on a source, anchored to spans and an optional exact selection (D-40).

``check_anchor`` resolves span references against the source and decides the
selection's ``quote_status``: ``verified`` when the quote occurs in an
anchored span, in one joined with its neighbor, or across the anchored spans
read in order. Without span ids the anchor is the whole source, and a quote is
checked against every span. Notes are never sent to a model.
"""

from __future__ import annotations

from collections.abc import Sequence

from protoneo.core.clock import now_iso
from protoneo.core.errors import NotFound, ValidationFailed
from protoneo.core.ids import new_id
from protoneo.core.reading import Anchor, Note
from protoneo.core.spec import Span
from protoneo.sources.service import SourceService
from protoneo.sources.verify import QuoteStatus, SpanLookup, verify_quote
from protoneo.store import NoteRow, Store

__all__ = ["NoteBook", "check_anchor"]


def check_anchor(spans: Sequence[Span], span_ids: Sequence[str], quote: str | None) -> Anchor:
    """The anchor with full span ids in reading order and the quote's status.

    Raises ``ValidationFailed`` when a span reference does not resolve in ``spans``.
    """
    lookup = SpanLookup(spans)
    anchored: list[Span] = []
    missing: list[str] = []
    for ref in dict.fromkeys(span_ids):
        span = lookup.resolve(ref)
        if span is None:
            missing.append(ref)
        elif span not in anchored:
            anchored.append(span)
    if missing:
        raise ValidationFailed(f"no span {', '.join(missing)} in this source")
    anchored.sort(key=lambda s: s.seq)
    text = (quote or "").strip()
    if not text:
        return Anchor(span_ids=[s.span_id for s in anchored])
    status = _quote_status(text, anchored or list(spans), lookup)
    return Anchor(span_ids=[s.span_id for s in anchored], quote=text, quote_status=status)


def _quote_status(quote: str, candidates: Sequence[Span], lookup: SpanLookup) -> QuoteStatus:
    for span in candidates:
        if verify_quote(quote, span, lookup.neighbors(span)) == "verified":
            return "verified"
    if len(candidates) > 1:
        joined = candidates[0].model_copy(update={"text": "\n".join(s.text for s in candidates)})
        return verify_quote(quote, joined)
    return "unverified"


def _note(row: NoteRow) -> Note:
    return Note(
        note_id=row.note_id, source_id=row.source_id, anchor=Anchor.model_validate(row.anchor),
        body=row.body, created_at=row.created_at, updated_at=row.updated_at,
    )  # fmt: skip


class NoteBook:
    """Create, list, edit and delete the notes on a source."""

    def __init__(self, store: Store, sources: SourceService) -> None:
        self._store = store
        self._sources = sources

    async def list(self, source_id: str, limit: int, offset: int = 0) -> tuple[list[Note], bool]:
        """Up to ``limit`` notes from ``offset`` in creation order, and whether more follow."""
        await self._sources.get(source_id)
        rows = await self._store.reading.notes(source_id, limit + 1, offset)
        return [_note(r) for r in rows[:limit]], len(rows) > limit

    async def create(
        self, source_id: str, span_ids: Sequence[str], quote: str | None, body: str
    ) -> Note:
        await self._sources.get(source_id)
        anchor = check_anchor(await self._sources.spans(source_id), span_ids, quote)
        stamp = now_iso()
        row = NoteRow(
            note_id=new_id("note"), source_id=source_id, anchor=anchor.model_dump(),
            body=body, created_at=stamp, updated_at=stamp,
        )  # fmt: skip
        async with self._store.tx() as tx:
            await self._store.reading.insert_note(tx, row)
        return _note(row)

    async def update(self, source_id: str, note_id: str, body: str) -> Note:
        await self._own(source_id, note_id)
        async with self._store.tx() as tx:
            await self._store.reading.update_note(tx, note_id, body, now_iso())
        return await self._own(source_id, note_id)

    async def delete(self, source_id: str, note_id: str) -> None:
        await self._own(source_id, note_id)
        async with self._store.tx() as tx:
            await self._store.reading.delete_note(tx, note_id)

    async def _own(self, source_id: str, note_id: str) -> Note:
        row = await self._store.reading.note(note_id)
        if row is None or row.source_id != source_id:
            raise NotFound(f"no note {note_id!r} on source {source_id!r}")
        return _note(row)
