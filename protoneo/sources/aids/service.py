"""Persistent, versioned aid cache. Ready source text is immutable; no LLM runs on read."""

from __future__ import annotations

import asyncio

from protoneo.core.aids import SourceAids
from protoneo.core.canonical import canonical_json, sha256_hex
from protoneo.core.errors import Conflict, NotFound
from protoneo.sources.aids.build import VERSION, build_aids
from protoneo.sources.segment import row_to_span
from protoneo.store import SourceRow, Store


def cache_key(row: SourceRow) -> str:
    """Include parse settings, parser version and description-bearing Markdown identity."""
    return sha256_hex(
        canonical_json(
            {
                "source": row.source_id,
                "content": row.content_hash,
                "options": row.parse_options_hash,
                "parser": row.parser,
                "parser_version": row.parser_version,
                "markdown": row.markdown_artifact,
                "crops": row.meta.get("crops", {}),
                "version": VERSION,
            }
        )
    )


class SourceAidsService:
    def __init__(self, store: Store) -> None:
        self._store = store
        self._lock = asyncio.Lock()

    async def get(self, source_id: str) -> SourceAids:
        async with self._lock:
            row = await self._store.sources.get(source_id)
            if row is None:
                raise NotFound(f"source {source_id} not found")
            if row.status != "ready":
                raise Conflict(f"source {source_id} is {row.status}; aids need a ready source")
            key = cache_key(row)
            saved = row.meta.get("aids_cache", {})
            if saved.get("key") == key:
                data = await self._store.artifacts.get(saved["artifact"])
                aids = SourceAids.model_validate_json(data)
                if aids.source_id != source_id or aids.version != VERSION:
                    raise ValueError("stored aids do not match their source or extractor version")
                return aids
            spans = [row_to_span(s) for s in await self._store.spans.list(source_id)]
            aids = await asyncio.to_thread(
                build_aids, source_id, row.content_hash, spans, row.meta.get("crops", {})
            )
            async with self._store.tx() as tx:
                artifact = await self._store.artifacts.put(
                    tx, aids.model_dump_json().encode(), "application/json"
                )
                await self._store.sources.set_aids_cache(tx, source_id, key, artifact)
            return aids
