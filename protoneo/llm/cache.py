"""LLM response cache, replay and cassettes (architecture section 13).

``CachedGateway(inner, store, mode)`` wraps any ``LLMGateway``:

- ``off`` passes every call through.
- ``capture`` always calls ``inner``, so a re-run samples fresh, and upserts
  every response. The latest response for a key wins, so the run that made it
  can export its cassette by run ID and replay strictly.
- ``record`` answers from the cache and stores each miss after calling ``inner``.
- ``replay`` answers from the cache and calls ``inner`` on a miss without storing.
- ``replay_strict`` answers from the cache and raises ``CacheMiss`` on a miss.

The key is the SHA-256 of the canonical request without its tags, so the same
prompt in another run hits. Streaming is a property of the call (``on_token``),
not of the request, so it never reaches the key. A hit re-emits its content
through ``on_token`` in chunks so streaming paths run under replay too.

A cassette is JSONL (gzip when the path ends in ``.gz``), one
``{cache_key, model, request, response}`` object per line in key order.
"""

from __future__ import annotations

import asyncio
import gzip
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, get_args

from protoneo.core.canonical import canonical_json, sha256_hex
from protoneo.core.clock import now_iso
from protoneo.core.errors import ProtoNeoError, ValidationFailed
from protoneo.core.spec import LLMCacheMode
from protoneo.llm.gateway import LLMGateway, TokenCallback
from protoneo.llm.types import LLMRequest, LLMResult, ModelInfo
from protoneo.store import CacheRow, Store

__all__ = [
    "CACHE_MODES",
    "CacheMiss",
    "CachedGateway",
    "cache_key",
    "export_cassette",
    "import_cassette",
    "parse_cache_mode",
    "request_digest",
]

CACHE_MODES: tuple[str, ...] = get_args(LLMCacheMode)
REPLAY_CHUNK = 32
_KEY_FIELDS = (
    "model", "messages", "tools", "tool_choice", "response_format", "inference", "seed",
)  # fmt: skip


class CacheMiss(ProtoNeoError):
    """``replay_strict`` found no cached response for a request."""

    type_uri = "urn:protoneo:error:llm-cache-miss"
    title = "LLM cache miss"
    status = 500


def parse_cache_mode(value: str | None) -> LLMCacheMode:
    """``value`` as a cache mode; empty or ``None`` is ``off``."""
    mode = (value or "off").strip().lower()
    if mode not in CACHE_MODES:
        raise ValidationFailed(f"unknown LLM cache mode {value!r}; expected one of {CACHE_MODES}")
    return mode  # type: ignore[return-value]


def cache_key(req: LLMRequest) -> str:
    """SHA-256 of the canonical request fields that decide the response."""
    return sha256_hex(canonical_json(req.model_dump(include=set(_KEY_FIELDS))))


def request_digest(req: LLMRequest) -> str:
    """The first 16 hex characters of ``cache_key``, for error messages."""
    return cache_key(req)[:16]


class CachedGateway:
    """An ``LLMGateway`` that records responses to and replays them from the store."""

    def __init__(self, inner: LLMGateway, store: Store, mode: LLMCacheMode) -> None:
        self.inner = inner
        self.store = store
        self.mode: LLMCacheMode = parse_cache_mode(mode)
        self.hits = 0
        self.misses = 0
        self._locks: dict[str, asyncio.Lock] = {}

    def capabilities(self, model: str) -> ModelInfo:
        return self.inner.capabilities(model)

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        if self.mode == "off":
            return await self.inner.generate(req, on_token=on_token)
        key = cache_key(req)
        if self.mode == "capture":
            result = await self.inner.generate(req, on_token=on_token)
            await self._put(key, req, result, replace=True)
            return result
        # Identical concurrent requests share one inner call, so a recording holds
        # the answer every caller saw.
        async with self._locks.setdefault(key, asyncio.Lock()):
            row = await self.store.llm_cache.get(key)
            if row is not None:
                self.hits += 1
                return _replay(row, on_token)
            self.misses += 1
            if self.mode == "replay_strict":
                raise CacheMiss(
                    f"no cached response for model {req.model!r}, request {key[:16]}",
                    model=req.model, request_digest=key[:16], tags=dict(req.tags),
                )
            result = await self.inner.generate(req, on_token=on_token)
            if self.mode == "record":
                await self._put(key, req, result)
            return result

    async def _put(
        self, key: str, req: LLMRequest, result: LLMResult, *, replace: bool = False
    ) -> None:
        row = CacheRow(
            cache_key=key, model=req.model, request=req.model_dump(mode="json"),
            response=result.model_dump(mode="json"), created_at=now_iso(),
        )  # fmt: skip
        async with self.store.tx() as tx:
            if replace:
                await self.store.llm_cache.upsert(tx, row)
            else:
                await self.store.llm_cache.put(tx, row)


def _replay(row: CacheRow, on_token: TokenCallback | None) -> LLMResult:
    result = LLMResult.model_validate(row.response).model_copy(update={"cached": True})
    if on_token is not None:
        text = result.content
        for start in range(0, len(text), REPLAY_CHUNK):
            on_token(text[start : start + REPLAY_CHUNK])
    return result


# Cassettes


def _write_text(path: Path, text: str) -> None:
    data = text.encode("utf-8")
    # gzip.compress writes no file name, and mtime 0 makes re-exports byte-identical.
    path.write_bytes(gzip.compress(data, mtime=0) if path.suffix == ".gz" else data)


def _read_text(path: Path) -> str:
    data = path.read_bytes()
    return (gzip.decompress(data) if path.suffix == ".gz" else data).decode("utf-8")


async def export_cassette(
    store: Store, path: Path, *, run_id: str | None = None, source_id: str | None = None
) -> int:
    """Write cached rows as a cassette: those recorded by ``run_id`` or tagged with
    ``source_id`` (reader exchanges on that source), or all rows without either."""
    rows = await store.llm_cache.rows(run_id=run_id, source_id=source_id)
    lines = [
        json.dumps({"cache_key": r.cache_key, "model": r.model, "request": r.request,
                    "response": r.response}, sort_keys=True, ensure_ascii=False) + "\n"
        for r in rows
    ]  # fmt: skip
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_text(path, "".join(lines))
    return len(rows)


def _lines(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    for number, text in enumerate(_read_text(path).splitlines(), 1):
        if text.strip():
            yield number, json.loads(text)


def _checked_row(number: int, line: dict[str, Any], created_at: str) -> CacheRow:
    req = LLMRequest.model_validate(line["request"])
    LLMResult.model_validate(line["response"])
    key = cache_key(req)
    if key != line["cache_key"] or req.model != line["model"]:
        raise ValidationFailed(
            f"cassette line {number}: cache_key does not match its request "
            f"(stored {str(line['cache_key'])[:16]}, computed {key[:16]})"
        )
    return CacheRow(
        cache_key=key, model=req.model, request=line["request"],
        response=line["response"], created_at=created_at,
    )  # fmt: skip


async def import_cassette(store: Store, path: Path) -> int:
    """Load a cassette into the cache. Keys already cached keep their response.

    Every line's key is recomputed from its request, so a hand-edited or
    stale cassette fails here instead of missing during a replay.
    """
    created = now_iso()
    rows = [_checked_row(n, line, created) for n, line in _lines(path)]
    stored = 0
    async with store.tx() as tx:
        for row in rows:
            stored += await store.llm_cache.put(tx, row)
    return stored
