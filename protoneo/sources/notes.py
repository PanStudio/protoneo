"""Private notes on a source, anchored to spans and an optional exact selection (D-40).

``check_anchor`` resolves span references against the source and decides the
selection's ``quote_status``: ``verified`` when the quote occurs in an
anchored span, in one joined with its neighbor, or across the anchored spans
read in order. Without span ids the anchor is the whole source, and a quote is
checked against every span. Notes are never sent to a model.

A note leaves the book only when the human sends it: ``outgoing`` checks the
run read the note's source and turns the anchor into citations the run can
verify; the caller appends the event. The note itself stays private and unchanged.
"""

from __future__ import annotations

from collections.abc import Sequence

from protoneo.core.clock import now_iso
from protoneo.core.errors import NotFound, ValidationFailed
from protoneo.core.ids import new_id
from protoneo.core.reading import Anchor, Note
from protoneo.core.spec import Citation, RunSpec, Span
from protoneo.sources.service import SourceService
from protoneo.sources.verify import QuoteStatus, SpanLookup, verify_quote
from protoneo.store import NoteRow, Store

__all__ = ["NoteBook", "check_anchor", "check_run_reads", "note_citations"]

_QUOTE_LIMIT = 600
"""``Citation.quote``'s limit; a longer selection is cited by its opening words."""
_OPENING_LIMIT = 160
_Citations = list[Citation]
"""Named outside ``NoteBook``, whose ``list`` method shadows the builtin there."""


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


async def check_run_reads(store: Store, run_id: str, source_id: str) -> None:
    """Raise ``ValidationFailed`` unless run ``run_id`` exists and read ``source_id``."""
    run = await store.runs.get(run_id)
    if run is None:
        raise ValidationFailed(f"run {run_id!r} not found")
    if source_id not in RunSpec.model_validate(run.spec).sources:
        raise ValidationFailed(f"run {run_id!r} did not read source {source_id!r}")


def note_citations(note: Note, spans: Sequence[Span]) -> list[Citation]:
    """The note's anchor as span citations a run can verify.

    A verified quote is cited on each anchored span that holds it (with its
    neighbors). When the note anchors the whole source it is cited on the first
    span holding it alone, or else on the first holding it with a neighbor. Other
    anchored spans are cited by their opening words. A note with neither spans
    nor a verified quote cites nothing.
    """
    lookup = SpanLookup(spans)
    verified = note.anchor.quote_status == "verified"
    quote = _clip(note.anchor.quote or "", _QUOTE_LIMIT) if verified else ""

    def holds(span: Span, alone: bool = False) -> bool:
        near = (None, None) if alone else lookup.neighbors(span)
        return bool(quote) and verify_quote(quote, span, near) == "verified"

    anchored = [s for ref in note.anchor.span_ids if (s := lookup.resolve(ref)) is not None]
    if not anchored:
        found = next((s for s in spans if holds(s, alone=True)), None)
        found = found or next((s for s in spans if holds(s)), None)
        anchored = [found] if found else []
    return [
        Citation(span_id=s.span_id, quote=quote if holds(s) else _clip(s.text, _OPENING_LIMIT))
        for s in anchored
    ]


def _clip(text: str, limit: int) -> str:
    """``text`` with its spacing collapsed, cut at a word boundary to ``limit`` characters."""
    words = " ".join(text.split())
    if len(words) <= limit:
        return words
    cut = words.rfind(" ", 0, limit + 1)
    return words[: cut if cut > 0 else limit]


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
        await self.get(source_id, note_id)
        async with self._store.tx() as tx:
            await self._store.reading.update_note(tx, note_id, body, now_iso())
        return await self.get(source_id, note_id)

    async def delete(self, source_id: str, note_id: str) -> None:
        await self.get(source_id, note_id)
        async with self._store.tx() as tx:
            await self._store.reading.delete_note(tx, note_id)

    async def outgoing(
        self, source_id: str, note_id: str, run_id: str
    ) -> tuple[Note, _Citations]:
        """The note and its anchor as citations, for the human to send into ``run_id``.

        404 for a note not on this source; 422 when the run did not read it.
        """
        note = await self.get(source_id, note_id)
        await check_run_reads(self._store, run_id, source_id)
        return note, note_citations(note, await self._sources.spans(source_id))

    async def get(self, source_id: str, note_id: str) -> Note:
        row = await self._store.reading.note(note_id)
        if row is None or row.source_id != source_id:
            raise NotFound(f"no note {note_id!r} on source {source_id!r}")
        return _note(row)
