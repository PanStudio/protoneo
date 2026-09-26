"""An operating-system lock held for the lifetime of a local server."""

from __future__ import annotations

import importlib
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from protoneo.core.errors import Conflict


@contextmanager
def server_lock(home: Path) -> Iterator[None]:
    home.mkdir(parents=True, exist_ok=True)
    # Keep the inode: deleting a lock file can allow two independent locks.
    with (home / "server.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                msvcrt: Any = importlib.import_module("msvcrt")

                handle.write(b"\0")
                handle.flush()
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise Conflict(f"Another ProtoNeo server is using {home}") from exc
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
