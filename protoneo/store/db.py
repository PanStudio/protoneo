"""SQLite connection management: one serialized writer, dedicated readers (§5.1).

The writer connection lives on a dedicated thread, and ``Database.tx()`` hands
out a ``Tx`` under an ``asyncio.Lock``. A transaction starts with
``BEGIN IMMEDIATE`` so other processes that share the file block on
``busy_timeout`` instead of failing midway. Reads run on their own reader
thread with their own connection, never on the event loop. In WAL mode every
read sees the latest committed state.

There is one reader thread by default. The sqlite3 module hands the GIL back
and forth on every row step, so concurrent reads on many threads convoy on the
GIL: an eight-request page burst took 2.5 times longer on the default executor
with eight readers than on a single reader thread.
"""

from __future__ import annotations

import asyncio
import queue
import sqlite3
from collections.abc import AsyncIterator, Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, TypeVar

__all__ = ["Database", "Params", "Tx", "connect"]

T = TypeVar("T")
Params = Sequence[Any] | dict[str, Any]

BUSY_TIMEOUT_MS = 10_000
READER_THREADS = 1


def connect(path: Path) -> sqlite3.Connection:
    """Open a connection with the kernel pragmas. Transactions are explicit."""
    conn = sqlite3.connect(
        str(path), isolation_level=None, check_same_thread=False, timeout=BUSY_TIMEOUT_MS / 1000
    )
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA temp_store = MEMORY")
    conn.execute("PRAGMA cache_size = -16384")
    conn.execute("PRAGMA mmap_size = 67108864")
    return conn


class Tx:
    """A write transaction. Valid only inside ``Database.tx()``."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self.closed = False

    async def run(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        """Run ``fn`` with the writer connection on the writer thread."""
        if self.closed:
            raise RuntimeError("transaction is closed")
        return await self._db._on_writer(fn)

    async def execute(self, sql: str, params: Params = ()) -> int:
        """Execute one statement and return the affected row count."""
        return await self.run(lambda c: c.execute(sql, params).rowcount)

    async def executemany(self, sql: str, rows: Iterable[Params]) -> int:
        batch = list(rows)
        return await self.run(lambda c: c.executemany(sql, batch).rowcount)

    async def fetchone(self, sql: str, params: Params = ()) -> sqlite3.Row | None:
        row: sqlite3.Row | None = await self.run(lambda c: c.execute(sql, params).fetchone())
        return row

    async def fetchall(self, sql: str, params: Params = ()) -> list[sqlite3.Row]:
        return await self.run(lambda c: c.execute(sql, params).fetchall())


class Database:
    """Owns the writer connection and its thread, and the reader threads and connections."""

    def __init__(self, path: Path, readers: int = READER_THREADS) -> None:
        self.path = path
        self._writer_thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="store-writer")
        self._reader_threads = ThreadPoolExecutor(
            max_workers=readers, thread_name_prefix="store-reader"
        )
        self._writer: sqlite3.Connection | None = None
        self._lock = asyncio.Lock()
        self._readers: queue.Queue[sqlite3.Connection] = queue.Queue()
        self._reader_count = readers
        self._all_readers: list[sqlite3.Connection] = []

    async def open(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._writer = await self._on_writer(lambda _: connect(self.path))
        for _ in range(self._reader_count):
            conn = connect(self.path)
            self._all_readers.append(conn)
            self._readers.put(conn)

    async def close(self) -> None:
        async with self._lock:
            if self._writer is not None:
                writer = self._writer
                await self._on_writer(lambda _: writer.close())
                self._writer = None
            self._reader_threads.shutdown(wait=True)
            for conn in self._all_readers:
                conn.close()
            self._all_readers.clear()
        self._writer_thread.shutdown(wait=True)

    async def _on_writer(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._writer_thread, self._call_writer, fn)

    def _call_writer(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        # The writer is None only while it is being opened, when fn ignores its argument.
        return fn(self._writer)  # type: ignore[arg-type]

    @asynccontextmanager
    async def tx(self) -> AsyncIterator[Tx]:
        """A single-writer transaction. Commits on exit, rolls back on error."""
        async with self._lock:
            tx = Tx(self)
            await self._on_writer(lambda c: c.execute("BEGIN IMMEDIATE"))
            try:
                yield tx
            except BaseException:
                tx.closed = True
                await asyncio.shield(self._on_writer(lambda c: c.execute("ROLLBACK")))
                raise
            tx.closed = True
            try:
                await self._on_writer(lambda c: c.execute("COMMIT"))
            except BaseException:
                await asyncio.shield(self._on_writer(_rollback_if_open))
                raise

    async def read(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        """Run ``fn`` on a reader connection in a reader thread."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._reader_threads, self._call_reader, fn)

    def _call_reader(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        conn = self._readers.get()
        try:
            return fn(conn)
        finally:
            self._readers.put(conn)

    async def fetchone(self, sql: str, params: Params = ()) -> sqlite3.Row | None:
        row: sqlite3.Row | None = await self.read(lambda c: c.execute(sql, params).fetchone())
        return row

    async def fetchall(self, sql: str, params: Params = ()) -> list[sqlite3.Row]:
        return await self.read(lambda c: c.execute(sql, params).fetchall())

    async def raw_writer(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        """Run ``fn`` on the writer outside any transaction. Used by migrations."""
        async with self._lock:
            return await self._on_writer(fn)


def _rollback_if_open(conn: sqlite3.Connection) -> None:
    if conn.in_transaction:
        conn.execute("ROLLBACK")
