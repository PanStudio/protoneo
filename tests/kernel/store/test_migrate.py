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


async def test_future_schema_is_rejected(store: Store) -> None:
    from protoneo.core.errors import ProtoNeoError

    async with store.tx() as tx:
        await tx.execute("INSERT INTO schema_migrations VALUES ('kernel', 9999, 'future')")
    with pytest.raises(ProtoNeoError, match="Downgrades are unsupported"):
        await store.migrate()


async def test_failed_migration_rolls_back_schema_and_marker(store: Store, tmp_path: Path) -> None:
    directory = tmp_path / "broken"
    directory.mkdir()
    migration = directory / "0001_init.sql"
    migration.write_text(
        "CREATE TABLE app_broken_items (id TEXT PRIMARY KEY);INSERT INTO missing_table VALUES (1);"
    )
    import sqlite3

    with pytest.raises(sqlite3.OperationalError):
        await store.apply_app_migrations("broken", directory)
    assert (
        await store.db.fetchone("SELECT name FROM sqlite_master WHERE name = 'app_broken_items'")
        is None
    )
    assert (
        await store.db.fetchone("SELECT version FROM schema_migrations WHERE scope = 'app:broken'")
        is None
    )
    migration.write_text("CREATE TABLE app_broken_items (id TEXT PRIMARY KEY);")
    assert await store.apply_app_migrations("broken", directory) == [1]
