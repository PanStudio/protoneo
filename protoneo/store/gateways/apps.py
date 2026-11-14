"""``AppTables``: raw SQL for an app, confined to its ``app_<name>_*`` tables (rule 4).

Every statement is checked twice. A conservative regex pass rejects schema and
connection statements and any table reference after ``FROM``, ``JOIN``,
``INTO``, ``UPDATE`` or ``TABLE`` that lacks the prefix, including comma lists
and CTE names. Then the statement is prepared under an SQLite authorizer that
denies reads and writes of any other table, which also covers views, triggers
and anything the regex cannot see.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable, Iterable
from typing import TypeVar

from protoneo.store.db import Database, Params, Tx
from protoneo.store.migrate import AppSchemaViolation, validate_app_name

__all__ = ["AppTables", "check_app_statement"]

T = TypeVar("T")

_COMMENT_RE = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)
_NAME = r"""["`\[]?([A-Za-z_][A-Za-z0-9_$]*)["`\]]?"""
_REF_RE = re.compile(r"\b(?:FROM|JOIN|INTO|UPDATE|TABLE)\s+" + _NAME, re.IGNORECASE)
_CTE_RE = re.compile(r"(?:\bWITH\s+(?:RECURSIVE\s+)?|,\s*)" + _NAME + r"\s+AS\s*\(", re.IGNORECASE)
_FROM_LIST_RE = re.compile(
    r"\bFROM\s+([^();]*?)(?=\b(?:WHERE|GROUP|ORDER|LIMIT|LEFT|RIGHT|INNER|OUTER|CROSS|"
    r"NATURAL|FULL|JOIN|ON|UNION|EXCEPT|INTERSECT|HAVING|WINDOW|RETURNING)\b|[();]|$)",
    re.IGNORECASE | re.DOTALL,
)
_FORBIDDEN_RE = re.compile(
    r"^\s*(PRAGMA|ATTACH|DETACH|VACUUM|CREATE|ALTER|DROP|BEGIN|COMMIT|END|ROLLBACK|"
    r"SAVEPOINT|RELEASE|REINDEX|ANALYZE)\b|\bsqlite_\w+",
    re.IGNORECASE,
)
_ALLOWED_ACTIONS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
_TABLE_ACTIONS = {
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_INSERT,
    sqlite3.SQLITE_UPDATE,
    sqlite3.SQLITE_DELETE,
}


def check_app_statement(app_name: str, sql: str) -> None:
    """Raise ``AppSchemaViolation`` unless every table ``sql`` names is ``app_<name>_*``."""
    prefix = f"app_{validate_app_name(app_name)}_"
    text = _COMMENT_RE.sub(" ", sql)
    forbidden = _FORBIDDEN_RE.search(text)
    if forbidden:
        raise AppSchemaViolation(f"statement not allowed through AppTables: {forbidden.group(0)}")
    names = {m.group(1) for m in _REF_RE.finditer(text)}
    names |= {m.group(1) for m in _CTE_RE.finditer(text)}
    for match in _FROM_LIST_RE.finditer(text):
        for part in match.group(1).split(","):
            head = re.match(r"\s*" + _NAME, part)
            if head:
                names.add(head.group(1))
    bad = sorted(n for n in names if not n.lower().startswith(prefix))
    if bad:
        raise AppSchemaViolation(
            f"app {app_name!r} statement names tables outside {prefix}*: {', '.join(bad)}"
        )


class AppTables:
    """Namespaced SQL for one app. Writes take a ``Tx``; reads run on the reader thread."""

    def __init__(self, db: Database, app_name: str) -> None:
        self._db = db
        self.name = validate_app_name(app_name)
        self.prefix = f"app_{self.name}_"

    async def execute(self, tx: Tx, sql: str, params: Params = ()) -> int:
        check_app_statement(self.name, sql)
        return await tx.run(self._guarded(lambda c: c.execute(sql, params).rowcount))

    async def executemany(self, tx: Tx, sql: str, rows: Iterable[Params]) -> int:
        check_app_statement(self.name, sql)
        batch = list(rows)
        return await tx.run(self._guarded(lambda c: c.executemany(sql, batch).rowcount))

    async def fetchall(
        self, sql: str, params: Params = (), *, tx: Tx | None = None
    ) -> list[sqlite3.Row]:
        """Rows for ``sql``. With ``tx``, reads through the writer and sees its writes."""
        check_app_statement(self.name, sql)
        fn = self._guarded(lambda c: c.execute(sql, params).fetchall())
        return await (tx.run(fn) if tx is not None else self._db.read(fn))

    async def fetchone(
        self, sql: str, params: Params = (), *, tx: Tx | None = None
    ) -> sqlite3.Row | None:
        rows = await self.fetchall(sql, params, tx=tx)
        return rows[0] if rows else None

    def _guarded(self, fn: Callable[[sqlite3.Connection], T]) -> Callable[[sqlite3.Connection], T]:
        def run(conn: sqlite3.Connection) -> T:
            denied: list[str] = []

            def authorize(
                action: int, arg1: str | None, arg2: str | None, db: str | None, src: str | None
            ) -> int:
                if action in _ALLOWED_ACTIONS:
                    return sqlite3.SQLITE_OK
                if action in _TABLE_ACTIONS and arg1 is not None and arg1.startswith(self.prefix):
                    return sqlite3.SQLITE_OK
                denied.append(f"action {action} on {arg1}")
                return sqlite3.SQLITE_DENY

            conn.set_authorizer(authorize)
            try:
                return fn(conn)
            except sqlite3.DatabaseError as exc:
                if denied:
                    raise AppSchemaViolation(
                        f"app {self.name!r} not authorized: {'; '.join(denied)}"
                    ) from exc
                raise
            finally:
                conn.set_authorizer(None)

        return run
