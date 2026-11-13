"""SQLite (WAL) connection management, migrations and table gateways (§5).

This is the only package that writes SQL. ``Store.open`` returns a store whose
gateway attributes read through pooled reader connections and write through a
``Tx`` from ``Store.tx()``, so one transaction can commit a turn row, its
artifacts and its ledger rows together (I-4).
"""

from __future__ import annotations

import sqlite3
from contextlib import AbstractAsyncContextManager
from pathlib import Path

from protoneo.store.artifacts import ArtifactStore
from protoneo.store.db import Database, Tx
from protoneo.store.gateways import (
    AppTables,
    ArtifactRow,
    CacheGateway,
    CacheRow,
    ConversationRow,
    EnsembleGateway,
    EnsembleRow,
    EventGateway,
    EventRow,
    ExchangeRow,
    JobGateway,
    JobRow,
    LedgerGateway,
    LedgerRow,
    NoteRow,
    ReadingGateway,
    ReportGateway,
    ReportRow,
    RunGateway,
    RunRow,
    SourceGateway,
    SourceRow,
    SpanGateway,
    SpanHit,
    SpanRow,
    StepGateway,
    StepRow,
    TurnGateway,
    TurnRow,
)
from protoneo.store.migrate import (
    KERNEL_MIGRATIONS,
    READING_MIGRATIONS,
    READING_SCOPE,
    AppSchemaViolation,
    app_scope,
    apply_migrations,
    check_app_sql,
    load_migrations,
)
from protoneo.store.paths import artifact_dir_for

__all__ = [
    "AppSchemaViolation",
    "AppTables",
    "ArtifactRow",
    "ArtifactStore",
    "CacheRow",
    "ConversationRow",
    "EnsembleRow",
    "EventRow",
    "ExchangeRow",
    "JobRow",
    "LedgerRow",
    "NoteRow",
    "ReportRow",
    "RunRow",
    "SourceRow",
    "SpanHit",
    "SpanRow",
    "StepRow",
    "Store",
    "TurnRow",
    "Tx",
]


_KERNEL_INDEXES = (
    "CREATE INDEX IF NOT EXISTS runs_by_created ON runs (created_at DESC, run_id DESC)",
    "CREATE INDEX IF NOT EXISTS runs_by_app_created ON runs (app, created_at DESC, run_id DESC)",
    "CREATE INDEX IF NOT EXISTS runs_by_status_created "
    "ON runs (status, created_at DESC, run_id DESC)",
    "CREATE INDEX IF NOT EXISTS runs_by_ensemble ON runs (ensemble_id, created_at, run_id)",
    "CREATE INDEX IF NOT EXISTS sources_by_ws_created "
    "ON sources (workspace_id, created_at, source_id)",
    "CREATE INDEX IF NOT EXISTS turns_by_run_step "
    "ON turns (run_id, step_index, created_at, turn_id)",
    "CREATE INDEX IF NOT EXISTS reports_by_run_tpl_rev "
    "ON reports (run_id, template_id, revision DESC)",
)


class Store:
    """The kernel store: one database file plus its artifact directory."""

    def __init__(self, db: Database, artifact_root: Path) -> None:
        self.db = db
        self.path = db.path
        self.runs = RunGateway(db)
        self.steps = StepGateway(db)
        self.turns = TurnGateway(db)
        self.ledger = LedgerGateway(db)
        self.events = EventGateway(db)
        self.sources = SourceGateway(db)
        self.spans = SpanGateway(db)
        self.artifacts = ArtifactStore(db, artifact_root)
        self.reports = ReportGateway(db)
        self.ensembles = EnsembleGateway(db)
        self.jobs = JobGateway(db)
        self.llm_cache = CacheGateway(db)
        self.reading = ReadingGateway(db)

    @classmethod
    async def open(
        cls, path: Path, *, migrate: bool = True, artifact_root: Path | None = None
    ) -> Store:
        """Open (and by default migrate) the database at ``path``."""
        db = Database(Path(path))
        await db.open()
        store = cls(db, artifact_root or artifact_dir_for(Path(path)))
        try:
            if migrate:
                await store.migrate()
        except BaseException:
            await db.close()
            raise
        return store

    async def close(self) -> None:
        await self.db.close()

    def tx(self) -> AbstractAsyncContextManager[Tx]:
        """A single-writer transaction: commits on exit, rolls back on error."""
        return self.db.tx()

    def app(self, app_name: str) -> AppTables:
        """Raw SQL confined to ``app_<app_name>_*`` tables."""
        return AppTables(self.db, app_name)

    async def migrate(self) -> list[int]:
        """Apply pending kernel migrations, then the reading ones. Returns the versions applied."""
        kernel = load_migrations(KERNEL_MIGRATIONS)
        reading = load_migrations(READING_MIGRATIONS)

        def apply(conn: sqlite3.Connection) -> list[int]:
            done = apply_migrations(conn, "kernel", kernel)
            done += apply_migrations(conn, READING_SCOPE, reading)
            for ddl in _KERNEL_INDEXES:
                conn.execute(ddl)
            return done

        return await self.db.raw_writer(apply)

    async def apply_app_migrations(self, app_name: str, directory: Path) -> list[int]:
        """Apply an app's migrations after checking every table is ``app_<name>_*``."""
        migrations = load_migrations(Path(directory))
        for migration in migrations:
            check_app_sql(app_name, migration.sql)
        scope = app_scope(app_name)
        return await self.db.raw_writer(lambda c: apply_migrations(c, scope, migrations))
