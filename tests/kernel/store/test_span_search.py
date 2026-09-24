"""Span search ranks by bm25 and never passes user text to FTS5 as syntax."""

from __future__ import annotations

from protoneo.core.clock import now_iso
from protoneo.store import SourceRow, SpanRow, Store


async def test_search_ranks_and_sanitizes(store: Store) -> None:
    source = SourceRow(
        source_id="src_a",
        kind="text",
        title="t",
        mime="text/plain",
        content_hash="c",
        parser="text",
        parser_version="1",
        parse_options_hash="o",
        created_at=now_iso(),
    )
    texts = ["The cache warms slowly.", "Latency drops when the cache is warm.", "Unrelated."]
    spans = [
        SpanRow(source_id="src_a", span_id=f"s{i}", seq=i, kind="para", locator="{}", text=t)
        for i, t in enumerate(texts)
    ]
    async with store.tx() as tx:
        await store.sources.insert(tx, source)
        await store.spans.insert_many(tx, spans)

    hits = await store.spans.search(["src_a"], 'latency "cache" AND (NOT* -', k=5)
    assert [h.span.span_id for h in hits] == ["s1", "s0"]
    assert hits[0].score >= hits[1].score
    assert await store.spans.search(["src_a"], '"*()', k=5) == []
    assert await store.spans.search(["other"], "cache", k=5) == []
