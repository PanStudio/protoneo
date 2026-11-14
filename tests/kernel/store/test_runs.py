from __future__ import annotations

from typing import Any

from protoneo.core.canonical import canonical_json, sha256_hex
from protoneo.core.clock import now_iso
from protoneo.store import RunRow, Store
from protoneo.store.gateways.runs import RunGateway


async def _insert(store: Store, run_id: str, spec: dict[str, Any]) -> None:
    row = RunRow(
        run_id=run_id, app="generic", spec=spec, spec_hash=sha256_hex(canonical_json(spec)),
        status="created", created_at=now_iso(),
    )  # fmt: skip
    async with store.tx() as tx:
        await store.runs.insert(tx, row)


async def test_a_spec_is_decoded_once_per_hash_and_every_read_returns_it(store: Store) -> None:
    shared, other = {"seed": 1, "title": "shared"}, {"seed": 2, "title": "other"}
    for run_id, spec in (("run_a", shared), ("run_b", shared), ("run_c", other)):
        await _insert(store, run_id, spec)

    first = await store.runs.get_many(["run_a", "run_b", "run_c"])
    assert {rid: r.spec for rid, r in first.items()} == {
        "run_a": shared, "run_b": shared, "run_c": other,
    }  # fmt: skip
    again = await store.runs.get_many(["run_a", "run_c"])
    assert again["run_a"].spec is first["run_a"].spec is first["run_b"].spec
    assert again["run_c"].spec is first["run_c"].spec
    listed = {r.run_id: r for r in await store.runs.list()}
    assert listed["run_b"].spec is first["run_b"].spec
    one = await store.runs.get("run_c")
    assert one is not None and one.spec is first["run_c"].spec
    assert await store.runs.get("run_nope") is None


async def test_a_batch_larger_than_the_spec_cache_still_reads_every_spec(store: Store) -> None:
    specs = {f"run_{i}": {"seed": i} for i in range(3)}
    for run_id, spec in specs.items():
        await _insert(store, run_id, spec)
    small = RunGateway(store.db, spec_cache=1)
    for _ in range(2):
        got = await small.get_many(list(specs))
        assert {rid: r.spec for rid, r in got.items()} == specs
