"""CachedGateway: record then replay_strict is exact, misses name the request, and
cassettes round-trip their keys."""

from __future__ import annotations

from pathlib import Path

import pytest

from protoneo.llm.cache import CachedGateway, CacheMiss, cache_key, export_cassette
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import ChatMessage, LLMRequest
from protoneo.store import Store
from tests.conftest import ReplayCassette


def _req(text: str, *, seed: int = 1, **tags: str) -> LLMRequest:
    return LLMRequest(
        model="m/one", messages=[ChatMessage(role="user", content=text)], seed=seed, tags=tags
    )


REQUESTS = [_req("alpha", run_id="run_a"), _req("beta", run_id="run_a"), _req("gamma")]


async def test_record_then_replay_strict_is_exact(tmp_path: Path) -> None:
    inner = ScriptedLLM(default=lambda r: f"answer to {r.messages[0].content} " * 5)
    store = await Store.open(tmp_path / "c.db")
    try:
        recorder = CachedGateway(inner, store, "record")
        recorded = [await recorder.generate(r) for r in REQUESTS]
        assert len(inner.calls) == 3

        replayer = CachedGateway(inner, store, "replay_strict")
        chunks: list[str] = []
        # Tags are not part of the key, so another run's identical prompt hits.
        replayed = [await replayer.generate(r.model_copy(update={"tags": {"run_id": "run_b"}}),
                                            on_token=chunks.append) for r in REQUESTS]  # fmt: skip
        assert len(inner.calls) == 3
        assert [r.model_copy(update={"cached": True}) for r in recorded] == replayed
        assert "".join(chunks) == "".join(r.content for r in recorded)
        assert len(chunks) > len(REQUESTS)

        with pytest.raises(CacheMiss) as miss:
            await replayer.generate(_req("alpha", seed=2))
        digest = cache_key(_req("alpha", seed=2))[:16]
        assert "m/one" in miss.value.detail and digest in miss.value.detail
        assert len(inner.calls) == 3
    finally:
        await store.close()


async def test_cassette_round_trip_preserves_keys(
    tmp_path: Path, replay_cassette: ReplayCassette
) -> None:
    store = await Store.open(tmp_path / "rec.db")
    try:
        recorder = CachedGateway(ScriptedLLM(default=lambda r: "ok"), store, "record")
        for r in REQUESTS:
            await recorder.generate(r)
        assert await export_cassette(store, tmp_path / "run_a.jsonl", run_id="run_a") == 2
        assert await export_cassette(store, tmp_path / "all.jsonl.gz") == 3
    finally:
        await store.close()

    async with replay_cassette(tmp_path / "all.jsonl.gz") as llm:
        rows = await llm.store.llm_cache.rows()
        assert sorted(r.cache_key for r in rows) == sorted(cache_key(r) for r in REQUESTS)
        assert [(await llm.generate(r)).cached for r in REQUESTS] == [True] * 3
        await export_cassette(llm.store, tmp_path / "again.jsonl.gz")
    first = (tmp_path / "all.jsonl.gz").read_bytes()
    assert (tmp_path / "again.jsonl.gz").read_bytes() == first


async def test_cassette_export_selects_rows_by_source_or_run(tmp_path: Path) -> None:
    store = await Store.open(tmp_path / "rec.db")
    tagged = [_req("delta", source_id="src_a"), _req("epsilon", source_id="src_a", run_id="run_a"),
              _req("zeta", source_id="src_b")]  # fmt: skip
    try:
        recorder = CachedGateway(ScriptedLLM(default=lambda r: "ok"), store, "record")
        for r in [*REQUESTS, *tagged]:
            await recorder.generate(r)

        async def count(**only: str) -> int:
            return await export_cassette(store, tmp_path / "out.jsonl", **only)

        assert await count(source_id="src_a") == 2 and await count(source_id="src_c") == 0
        assert await count(run_id="run_a") == 3
        assert await count(run_id="run_a", source_id="src_a") == 4
        assert await count() == 6
    finally:
        await store.close()
