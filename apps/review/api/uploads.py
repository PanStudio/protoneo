"""Upload helpers shared by the submission and batch routes. No client name becomes a
path without being reduced to safe segments first."""

from __future__ import annotations

import os
import re
from pathlib import Path

from fastapi import HTTPException
from starlette.datastructures import UploadFile

__all__ = ["client_name", "relative_parts", "save_upload", "upload_limit"]

_CHUNK = 1024 * 1024
_SUFFIX = re.compile(r"^\.[A-Za-z0-9]{1,10}$")
_UNSAFE = re.compile(r"[^A-Za-z0-9._ -]")
_MAX_DEPTH = 4


def upload_limit() -> int:
    return int(os.environ.get("PROTONEO_MAX_UPLOAD_MB", "100")) * 1024 * 1024


def client_name(filename: str | None) -> tuple[str, str]:
    """The safe suffix and title of a client file name. Neither becomes a path."""
    base = re.split(r"[\\/]", filename or "")[-1]
    base = "".join(ch for ch in base if ch.isprintable()).strip()[:200]
    suffix = Path(base).suffix
    return (suffix.lower() if _SUFFIX.match(suffix) else ""), base


def relative_parts(filename: str | None) -> list[str] | None:
    """A client's relative path (``packets/pap1/pap1.pdf``) as safe segments, or None when
    a segment is empty after cleaning, hidden, or the path is too deep."""
    raw = [s for s in re.split(r"[\\/]", filename or "") if s not in ("", ".")]
    parts = [_UNSAFE.sub("_", s).strip()[:120] for s in raw]
    if not parts or len(parts) > _MAX_DEPTH:
        return None
    if any(not s or s.startswith(".") or s == ".." for s in parts):
        return None
    return parts


async def save_upload(upload: UploadFile, target: Path, limit: int) -> None:
    size = 0
    with target.open("wb") as out:
        while chunk := await upload.read(_CHUNK):
            size += len(chunk)
            if size > limit:
                raise HTTPException(413, f"{upload.filename} exceeds {limit >> 20} MB")
            out.write(chunk)
