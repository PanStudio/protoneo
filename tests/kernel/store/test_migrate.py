"""Migrations are idempotent and app migrations stay inside their namespace."""

from __future__ import annotations

from pathlib import Path

import pytest

from protoneo.store import AppSchemaViolation, Store


async def test_rerun_is_noop(tmp_path: Path) -> None:
    path = tmp_path / "protoneo.db"
    first = await Store.open(path)
    await first.close()
    again = await Store.open(path)
    try:
        assert await again.migrate() == []
        rows = await again.db.fetchall("SELECT workspace_id FROM workspaces")
        assert [r[0] for r in rows] == ["ws_local"]
    finally:
        await again.close()


async def test_app_migration_rules(store: Store, tmp_path: Path) -> None:
    good = tmp_path / "good"
    good.mkdir()
    (good / "0001_init.sql").write_text(
        "CREATE TABLE app_demo_items (id TEXT PRIMARY KEY);\n"
        "CREATE INDEX app_demo_items_id ON app_demo_items (id);"
    )
    assert await store.apply_app_migrations("demo", good) == [1]
    assert await store.apply_app_migrations("demo", good) == []

    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "0001_init.sql").write_text("CREATE TABLE foo (id TEXT);")
    with pytest.raises(AppSchemaViolation, match="foo"):
        await store.apply_app_migrations("demo2", bad)
    assert await store.db.fetchone("SELECT name FROM sqlite_master WHERE name = 'foo'") is None
