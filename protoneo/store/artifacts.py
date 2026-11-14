"""Content-addressed artifact store (§5.1).

An artifact's id is the SHA-256 hex of its bytes. Blobs under 64 KB live inline
in the ``artifacts`` row. Larger blobs are written to
``<root>/<h[0:2]>/<h>`` and the row records the relative path. Files are written
atomically and never deleted by a rollback: an orphan file is harmless because
its name is its hash, and the next ``put`` of the same bytes reuses it.
"""

from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path

from protoneo.core.canonical import sha256_hex
from protoneo.core.clock import now_iso
from protoneo.core.errors import NotFound
from protoneo.store.db import Database, Tx
from protoneo.store.gateways.rows import ArtifactRow, from_db
from protoneo.store.paths import artifact_path

__all__ = ["INLINE_LIMIT", "ArtifactStore"]

INLINE_LIMIT = 64 * 1024


class ArtifactStore:
    def __init__(self, db: Database, root: Path) -> None:
        self._db = db
        self.root = root

    async def put(self, tx: Tx, data: bytes, mime: str) -> str:
        """Store ``data`` inside ``tx`` and return its artifact id. Idempotent."""
        artifact_id = sha256_hex(data)
        inline = len(data) < INLINE_LIMIT
        rel: str | None = None
        if not inline:
            rel = f"{artifact_id[:2]}/{artifact_id}"
            await tx.run(lambda _: _write_file(artifact_path(self.root, artifact_id), data))
        await tx.execute(
            "INSERT OR IGNORE INTO artifacts "
            "(artifact_id, mime, size, inline, path, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (artifact_id, mime, len(data), data if inline else None, rel, now_iso()),
        )
        return artifact_id

    async def meta(self, artifact_id: str) -> ArtifactRow | None:
        raw = await self._db.fetchone(
            "SELECT artifact_id, mime, size, NULL AS inline, path, created_at "
            "FROM artifacts WHERE artifact_id = ?",
            (artifact_id,),
        )
        return None if raw is None else from_db(ArtifactRow, raw)

    async def get(self, artifact_id: str) -> bytes:
        """The artifact's bytes. Raises ``NotFound`` if it is unknown."""
        raw = await self._db.fetchone(
            "SELECT inline, path FROM artifacts WHERE artifact_id = ?", (artifact_id,)
        )
        if raw is None:
            raise NotFound(f"artifact {artifact_id} not found")
        if raw["inline"] is not None:
            return bytes(raw["inline"])
        return await asyncio.to_thread(_read_file, self.root / raw["path"])

    async def get_text(self, artifact_id: str) -> str:
        return (await self.get(artifact_id)).decode("utf-8")


def _write_file(target: Path, data: bytes) -> None:
    if target.exists() and target.stat().st_size == len(data):
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _read_file(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except FileNotFoundError as exc:
        raise NotFound(f"artifact file missing: {path.name}") from exc
