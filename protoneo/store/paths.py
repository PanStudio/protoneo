"""Filesystem locations for the local store (architecture §5.1 and §19).

``PROTONEO_HOME`` defaults to the platform data directory for new users;
existing ``~/.protoneo`` directories remain in use. The database lives at
``$PROTONEO_HOME/data/protoneo.db`` unless ``PROTONEO_DB`` names another file.
Large artifacts live beside the database in ``artifacts/<h[0:2]>/<h>``.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

__all__ = ["artifact_dir_for", "artifact_path", "db_path", "protoneo_home"]


def protoneo_home(env: Mapping[str, str] | None = None) -> Path:
    """The ProtoNeo home directory."""
    source = os.environ if env is None else env
    raw = source.get("PROTONEO_HOME")
    if raw:
        return Path(raw).expanduser().resolve()
    # Preserve the existing location for users upgrading from older releases.
    legacy = Path.home() / ".protoneo"
    if legacy.exists():
        return legacy.resolve()
    if sys.platform == "win32":
        base = Path(source.get("LOCALAPPDATA", str(Path.home() / "AppData/Local")))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(source.get("XDG_DATA_HOME", str(Path.home() / ".local/share")))
    return (base / "protoneo").expanduser().resolve()


def db_path(env: Mapping[str, str] | None = None) -> Path:
    """The database file, honoring ``PROTONEO_DB``."""
    source = os.environ if env is None else env
    raw = source.get("PROTONEO_DB")
    if raw:
        return Path(raw).expanduser().resolve()
    return protoneo_home(source) / "data" / "protoneo.db"


def artifact_dir_for(database: Path) -> Path:
    """The artifact root that belongs to ``database`` (a sibling ``artifacts`` dir)."""
    return database.parent / "artifacts"


def artifact_path(root: Path, artifact_id: str) -> Path:
    """Content-addressed location of an artifact under ``root``."""
    return root / artifact_id[:2] / artifact_id
