"""Span search over the FTS5 index, ranked by bm25 (architecture §5.1, §8.4 pack mode)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from protoneo.store import Store

__all__ = ["SearchHit", "search_spans"]


@dataclass(frozen=True)
class SearchHit:
    """One ranked span. ``score`` is the negated bm25 rank, so higher is better."""

    span_id: str
    source_id: str
    seq: int
    kind: str
    score: float
    text: str


async def search_spans(
    store: Store, source_ids: Sequence[str], query: str, k: int = 10
) -> list[SearchHit]:
    """The top ``k`` spans of ``source_ids`` matching any word of ``query``, best first."""
    hits = await store.spans.search(list(source_ids), query, k)
    return [
        SearchHit(
            span_id=hit.span.span_id,
            source_id=hit.span.source_id,
            seq=hit.span.seq,
            kind=hit.span.kind,
            score=hit.score,
            text=hit.span.text,
        )
        for hit in hits
    ]
