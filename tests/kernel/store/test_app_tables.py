"""Rule 4: apps reach only their own app_<name>_* tables through AppTables."""

from __future__ import annotations

from pathlib import Path

import pytest

from protoneo.store import AppSchemaViolation, Store


@pytest.fixture
async def demo(store: Store, tmp_path: Path) -> Store:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0001_init.sql").write_text(
        "CREATE TABLE app_demo_notes (id INTEGER PRIMARY KEY, body TEXT NOT NULL);"
    )
    await store.apply_app_migrations("demo", migrations)
    return store


async def test_own_tables_work(demo: Store) -> None:
    tables = demo.app("demo")
    async with demo.tx() as tx:
        await tables.execute(tx, "INSERT INTO app_demo_notes (body) VALUES (?)", ("hi",))
    row = await tables.fetchone("SELECT body FROM app_demo_notes n WHERE n.id = 1")
    assert row is not None and row["body"] == "hi"


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM runs",
        "SELECT * FROM app_demo_notes, runs",
        "SELECT * FROM app_demo_notes JOIN ledger ON 1",
        "SELECT (SELECT count(*) FROM turns) FROM app_demo_notes",
        "WITH x AS (SELECT 1) SELECT * FROM x",
        "SELECT * FROM main.runs",
        'SELECT * FROM "runs"',
        "SELECT name FROM sqlite_master",
        "DROP TABLE app_demo_notes",
        "PRAGMA foreign_keys = OFF",
        "SELECT * FROM app_other_notes",
    ],
)
async def test_rejects_other_tables(demo: Store, sql: str) -> None:
    with pytest.raises(AppSchemaViolation):
        await demo.app("demo").fetchall(sql)


async def test_authorizer_catches_what_the_regex_misses(demo: Store) -> None:
    # A view is created by the kernel here only to hide a kernel table behind an app-shaped name.
    async with demo.tx() as tx:
        await tx.execute("CREATE VIEW app_demo_leak AS SELECT * FROM runs")
    with pytest.raises(AppSchemaViolation, match="not authorized"):
        await demo.app("demo").fetchall("SELECT * FROM app_demo_leak")
