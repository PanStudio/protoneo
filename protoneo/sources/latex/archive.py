"""LaTeX project loading: a single ``.tex`` file or a ``.zip`` of a project (D-21).

Archive members are read into memory, never written to disk, compiled or
executed. Every member name is checked before anything is read: absolute
paths, ``..`` components and symlinks reject the whole archive with
``UnsafeArchive``. The member count and the declared uncompressed size are
checked against the caps from the central directory before any member is
opened, and the bytes actually read are counted again while reading, so an
archive over the caps fails with ``ArchiveTooLarge`` before extraction
completes. Only text-like members are decoded. Images are listed as assets and
never read. Any other member is skipped and listed.
"""

from __future__ import annotations

import io
import re
import stat
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import IO, Any

from protoneo.core.errors import NotFound, ValidationFailed
from protoneo.store import SourceRow, Store

__all__ = [
    "IMAGE_SUFFIXES",
    "MAX_MEMBERS",
    "MAX_TOTAL_BYTES",
    "TEXT_SUFFIXES",
    "ZIP_MIME",
    "ArchiveTooLarge",
    "InvalidArchive",
    "LatexProject",
    "UnsafeArchive",
    "decode_text",
    "latex_files",
    "load_project",
    "read_zip",
]

MAX_MEMBERS = 500
MAX_TOTAL_BYTES = 200 * 1024 * 1024
ZIP_MIME = "application/zip"
_CHUNK = 64 * 1024

TEXT_SUFFIXES = frozenset(
    {
        ".tex", ".ltx", ".latex", ".bib", ".bbl", ".sty", ".cls", ".bst", ".clo", ".def",
        ".cfg", ".bbx", ".cbx", ".lbx", ".tikz", ".pgf", ".txt", ".md", ".csv", ".dat", ".tsv",
    }
)  # fmt: skip
IMAGE_SUFFIXES = frozenset(
    {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".eps", ".ps", ".svg", ".tif", ".tiff", ".bmp"}
)
_DRIVE_RE = re.compile(r"^[A-Za-z]:")


class UnsafeArchive(ValidationFailed):
    type_uri = "urn:protoneo:error:unsafe-archive"
    title = "Archive member path is unsafe"


class InvalidArchive(ValidationFailed):
    type_uri = "urn:protoneo:error:invalid-archive"
    title = "Archive is not a readable zip file"


class ArchiveTooLarge(ValidationFailed):
    type_uri = "urn:protoneo:error:archive-too-large"
    title = "Archive exceeds the size limits"


@dataclass(frozen=True)
class LatexProject:
    """Decoded text files by relative POSIX path, plus the members that were not read."""

    files: dict[str, str]
    container: str
    assets: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def decode_text(data: bytes) -> str:
    """UTF-8 (with or without BOM), else Latin-1. Line endings become ``\\n``."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _member_path(info: zipfile.ZipInfo) -> str:
    """The member's safe relative POSIX path. Raises ``UnsafeArchive`` otherwise."""
    name = info.filename
    if stat.S_ISLNK(info.external_attr >> 16):
        raise UnsafeArchive(f"archive member is a symlink: {name!r}")
    unified = name.replace("\\", "/")
    if unified.startswith("/") or _DRIVE_RE.match(unified):
        raise UnsafeArchive(f"archive member has an absolute path: {name!r}")
    parts = [p for p in unified.split("/") if p not in ("", ".")]
    if ".." in parts:
        raise UnsafeArchive(f"archive member escapes the archive root: {name!r}")
    return "/".join(parts)


def _check_caps(members: list[zipfile.ZipInfo], max_members: int, max_bytes: int) -> None:
    if len(members) > max_members:
        raise ArchiveTooLarge(f"archive has {len(members)} files; the limit is {max_members}")
    declared = sum(info.file_size for info in members)
    if declared > max_bytes:
        raise ArchiveTooLarge(
            f"archive expands to {declared} bytes; the limit is {max_bytes}"
        )


def _read_member(zf: zipfile.ZipFile, info: zipfile.ZipInfo, budget: int) -> bytes:
    """The member's bytes, failing as soon as more than ``budget`` bytes come out."""
    out = bytearray()
    with zf.open(info) as handle:
        while chunk := handle.read(_CHUNK):
            out.extend(chunk)
            if len(out) > budget:
                raise ArchiveTooLarge("archive expands beyond the size limit while reading")
    return bytes(out)


def read_zip(
    source: str | Path | bytes,
    *,
    max_members: int = MAX_MEMBERS,
    max_bytes: int = MAX_TOTAL_BYTES,
) -> LatexProject:
    """Load a zipped project with the path, symlink and size guards (D-21)."""
    handle: str | Path | IO[bytes] = io.BytesIO(source) if isinstance(source, bytes) else source
    try:
        zf = zipfile.ZipFile(handle)
    except zipfile.BadZipFile as exc:
        raise InvalidArchive(f"not a readable zip archive: {exc}") from exc
    with zf:
        members = [info for info in zf.infolist() if not info.is_dir()]
        paths = [_member_path(info) for info in members]
        _check_caps(members, max_members, max_bytes)
        files: dict[str, str] = {}
        assets: list[str] = []
        skipped: list[str] = []
        budget = max_bytes
        for info, path in zip(members, paths, strict=True):
            suffix = PurePosixPath(path).suffix.lower()
            if path.startswith("__MACOSX/") or suffix not in TEXT_SUFFIXES | IMAGE_SUFFIXES:
                skipped.append(path)
            elif suffix in IMAGE_SUFFIXES:
                assets.append(path)
            else:
                data = _read_member(zf, info, budget)
                budget -= len(data)
                files[path] = decode_text(data)
    return LatexProject(files=files, container="zip", assets=assets, skipped=skipped)


def load_project(path: str | Path, filename: str | None = None) -> LatexProject:
    """A project from a ``.zip`` archive, or a one-file project from a ``.tex`` file."""
    path = Path(path)
    name = filename or path.name
    if name.lower().endswith(".zip"):
        return read_zip(path)
    text = decode_text(path.read_bytes())
    return LatexProject(files={PurePosixPath(name).name: text}, container="tex")


async def latex_files(store: Store, source: SourceRow) -> dict[str, str]:
    """The text of each file a LaTeX source included, by path, in inclusion order.

    Reads the stored original artifact (the ``.tex`` file or the ``.zip``) so
    a viewer can show any file a span locator names.
    """
    info: dict[str, Any] = dict(source.meta.get("latex") or {})
    if not info or source.original_artifact is None:
        raise NotFound(f"source {source.source_id} is not a parsed LaTeX source")
    data = await store.artifacts.get(source.original_artifact)
    if source.mime == ZIP_MIME:
        project = read_zip(data)
    else:
        project = LatexProject(files={str(info["main"]): decode_text(data)}, container="tex")
    return {path: project.files[path] for path in info.get("files", []) if path in project.files}
