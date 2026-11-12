"""Numbered SQL migrations per scope (§5.2).

Files are named ``NNNN_<name>.sql``. The kernel scope is ``kernel``, the
reading room's is ``kernel.reading``, and an app's scope is ``app:<name>``.
Each file runs in its own transaction together with its ``schema_migrations``
row, so a failed file leaves no trace. App migrations may only create, alter
or drop tables named ``app_<name>_*``.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from protoneo.core.clock import now_iso
from protoneo.core.errors import ProtoNeoError

__all__ = [
    "KERNEL_MIGRATIONS",
    "READING_MIGRATIONS",
    "READING_SCOPE",
    "AppSchemaViolation",
    "Migration",
    "app_scope",
    "apply_migrations",
    "check_app_sql",
    "load_migrations",
    "validate_app_name",
]

KERNEL_MIGRATIONS = Path(__file__).parent / "migrations"
# Reading room tables version separately: a server without them ignores this
# scope, so a database that has them still opens in it.
READING_MIGRATIONS = Path(__file__).parent / "migrations_reading"
READING_SCOPE = "kernel.reading"

_FILE_RE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")
_APP_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_NAME = r"""["`\[]?([A-Za-z_][A-Za-z0-9_$]*)["`\]]?"""
_DDL_TABLE_RE = re.compile(
    r"\b(?:CREATE\s+(?:TEMP(?:ORARY)?\s+)?(?:VIRTUAL\s+)?TABLE|ALTER\s+TABLE|DROP\s+TABLE)"
    r"\s+(?:IF\s+(?:NOT\s+)?EXISTS\s+)?(?:main\s*\.\s*)?" + _NAME,
    re.IGNORECASE,
)
_RENAME_RE = re.compile(r"\bRENAME\s+TO\s+" + _NAME, re.IGNORECASE)
_ON_TABLE_RE = re.compile(
    r"\bCREATE\s+(?:UNIQUE\s+)?(?:INDEX|TRIGGER)\b[^;]*?\bON\s+" + _NAME, re.IGNORECASE
)
_COMMENT_RE = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)


class AppSchemaViolation(ProtoNeoError):
    """App SQL touched a table outside its ``app_<name>_`` namespace."""

    type_uri = "urn:protoneo:error:app-schema-violation"
    title = "App schema violation"
    status = 500


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str


def validate_app_name(name: str) -> str:
    if not _APP_NAME_RE.match(name):
        raise AppSchemaViolation(f"invalid app name {name!r}")
    return name


def app_scope(name: str) -> str:
    return f"app:{validate_app_name(name)}"


def load_migrations(directory: Path) -> list[Migration]:
    """Migrations in ``directory`` ordered by version. Duplicate versions are an error."""
    found: dict[int, Migration] = {}
    for path in sorted(directory.glob("*.sql")):
        match = _FILE_RE.match(path.name)
        if not match:
            raise ValueError(f"migration file name must match NNNN_name.sql: {path.name}")
        version = int(match.group(1))
        if version in found:
            raise ValueError(f"duplicate migration version {version} in {directory}")
        found[version] = Migration(version, path.stem, path.read_text(encoding="utf-8"))
    return [found[v] for v in sorted(found)]


def check_app_sql(app_name: str, sql: str) -> None:
    """Reject DDL in ``sql`` that names a table outside ``app_<name>_*``."""
    prefix = f"app_{validate_app_name(app_name)}_"
    text = _COMMENT_RE.sub(" ", sql)
    names = [m.group(1) for m in _DDL_TABLE_RE.finditer(text)]
    names += [m.group(1) for m in _RENAME_RE.finditer(text)]
    names += [m.group(1) for m in _ON_TABLE_RE.finditer(text)]
    bad = sorted({n for n in names if not n.lower().startswith(prefix)})
    if bad:
        raise AppSchemaViolation(
            f"app {app_name!r} migration names tables outside {prefix}*: {', '.join(bad)}"
        )


def apply_migrations(
    conn: sqlite3.Connection, scope: str, migrations: list[Migration]
) -> list[int]:
    """Apply pending ``migrations`` for ``scope``. Returns the versions applied."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "scope TEXT NOT NULL, version INTEGER NOT NULL, applied_at TEXT NOT NULL, "
        "PRIMARY KEY (scope, version))"
    )
    done = {
        row[0]
        for row in conn.execute("SELECT version FROM schema_migrations WHERE scope = ?", (scope,))
    }
    unknown = done - {migration.version for migration in migrations}
    if unknown:
        raise ProtoNeoError(
            f"database scope {scope!r} has unsupported migrations {sorted(unknown)}; "
            "this version cannot open it. Downgrades are unsupported."
        )
    applied: list[int] = []
    for migration in migrations:
        if migration.version in done:
            continue
        try:
            conn.execute("BEGIN IMMEDIATE")
            # Another process may have applied the migration while we waited.
            if conn.execute(
                "SELECT 1 FROM schema_migrations WHERE scope = ? AND version = ?",
                (scope, migration.version),
            ).fetchone():
                conn.execute("COMMIT")
                continue
            # executescript implicitly commits; execute complete SQL statements
            # individually so schema changes and their marker are atomic.
            statement = ""
            for character in migration.sql:
                statement += character
                if character == ";" and sqlite3.complete_statement(statement):
                    conn.execute(statement)
                    statement = ""
            if statement.strip():
                conn.execute(statement)
            conn.execute(
                "INSERT INTO schema_migrations (scope, version, applied_at) VALUES (?, ?, ?)",
                (scope, migration.version, now_iso()),
            )
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        applied.append(migration.version)
    return applied
