"""Filesystem locations for the local store (architecture §5.1 and §19).

``PROTONEO_HOME`` defaults to ``~/.protoneo``. The database lives at
``$PROTONEO_HOME/data/protoneo.db`` unless ``PROTONEO_DB`` names another file.
Large artifacts live beside the database in ``artifacts/<h[0:2]>/<h>``.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

__all__ = ["artifact_dir_for", "artifact_path", "db_path", "protoneo_home"]


def protoneo_home(env: Mapping[str, str] | None = None) -> Path:
    """The ProtoNeo home directory."""
    source = os.environ if env is None else env
    raw = source.get("PROTONEO_HOME")
    return Path(raw).expanduser() if raw else Path.home() / ".protoneo"


def db_path(env: Mapping[str, str] | None = None) -> Path:
    """The database file, honoring ``PROTONEO_DB``."""
    source = os.environ if env is None else env
    raw = source.get("PROTONEO_DB")
    if raw:
        return Path(raw).expanduser()
    return protoneo_home(source) / "data" / "protoneo.db"


def artifact_dir_for(database: Path) -> Path:
    """The artifact root that belongs to ``database`` (a sibling ``artifacts`` dir)."""
    return database.parent / "artifacts"


def artifact_path(root: Path, artifact_id: str) -> Path:
    """Content-addressed location of an artifact under ``root``."""
    return root / artifact_id[:2] / artifact_id
