"""Persistent AI-text hints. Ready source text is immutable and the hint is deterministic,
so it is computed once per parse and detector version. A version bump recomputes the hint
on the next read; an earlier stored report is never reinterpreted."""

from __future__ import annotations

import asyncio

from protoneo.core.aitext import AiTextReport
from protoneo.core.canonical import canonical_json, sha256_hex
from protoneo.core.errors import Conflict, NotFound
from protoneo.sources.aitext.detect import VERSION, analyze
from protoneo.sources.segment import row_to_span
from protoneo.store import SourceRow, Store

_FIELD = "ai_text_cache"


def cache_key(row: SourceRow) -> str:
    return sha256_hex(
        canonical_json(
            {
                "source": row.source_id,
                "content": row.content_hash,
                "options": row.parse_options_hash,
                "parser": row.parser,
                "parser_version": row.parser_version,
                "version": VERSION,
            }
        )
    )


class AiTextService:
    def __init__(self, store: Store) -> None:
        self._store = store
        self._lock = asyncio.Lock()

    async def get(self, source_id: str) -> AiTextReport:
        async with self._lock:
            row = await self._store.sources.get(source_id)
            if row is None:
                raise NotFound(f"source {source_id} not found")
            if row.status != "ready":
                raise Conflict(f"source {source_id} is {row.status}; the hint needs its text")
            key = cache_key(row)
            saved = row.meta.get(_FIELD, {})
            if saved.get("key") == key:
                data = await self._store.artifacts.get(saved["artifact"])
                return AiTextReport.model_validate_json(data)
            spans = [row_to_span(s) for s in await self._store.spans.list(source_id)]
            report = await asyncio.to_thread(analyze, spans, source_id)
            async with self._store.tx() as tx:
                artifact = await self._store.artifacts.put(
                    tx, report.model_dump_json().encode(), "application/json"
                )
                await self._store.sources.set_derived_cache(tx, source_id, _FIELD, key, artifact)
            return report
