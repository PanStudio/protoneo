"""Workspace validation and manuscript diff capture."""

from __future__ import annotations

import difflib
import hashlib
import os
from pathlib import Path

from apps.write.models import BrowseEntry, BrowseResult
from protoneo.sdk import ValidationFailed

_MANUSCRIPT_SUFFIXES = {".md", ".markdown", ".qmd", ".tex", ".bib", ".txt", ".rst", ".typ"}
_TEXT_SUFFIXES = _MANUSCRIPT_SUFFIXES | {".json", ".yaml", ".yml"}
# PanWrite keeps its project records in .planning; legacy WTF-P projects used .wtfp.
_PROJECT_DIRS = {".planning", ".wtfp"}
_SKIP_DIRS = {".git", ".venv", "node_modules", "build", "dist", ".next", "__pycache__"}
_MAX_FILES = 2000
_MAX_BYTES = 32 * 1024 * 1024
_MAX_FILE_BYTES = 8 * 1024 * 1024
_MAX_DIFF_BYTES = 12 * 1024 * 1024


def allowed_roots() -> list[Path]:
    configured = os.environ.get("PROTONEO_WRITE_ROOTS")
    return (
        [Path(p).expanduser().resolve() for p in configured.split(os.pathsep) if p]
        if configured else [Path.home().resolve()]
    )


def browse(path: str | None) -> BrowseResult:
    roots = allowed_roots()
    if path is None:
        return BrowseResult(
            path=None, parent=None,
            directories=[BrowseEntry(name=str(root), path=str(root)) for root in roots],
            files=[],
        )
    chosen = Path(path).expanduser().resolve()
    if not chosen.is_dir() or not any(chosen.is_relative_to(root) for root in roots):
        raise ValidationFailed("browse path is outside the allowed Write roots")
    parent = (
        str(chosen.parent)
        if any(chosen.parent.is_relative_to(root) for root in roots) else None
    )
    directories: list[BrowseEntry] = []
    files: list[BrowseEntry] = []
    for child in sorted(chosen.iterdir(), key=lambda item: item.name.lower()):
        if child.name.startswith(".") or child.is_symlink():
            continue
        entry = BrowseEntry(name=child.name, path=str(child))
        if child.is_dir():
            directories.append(entry)
        elif child.is_file() and child.suffix.lower() in _MANUSCRIPT_SUFFIXES:
            files.append(entry)
        if len(directories) + len(files) >= 500:
            break
    return BrowseResult(
        path=str(chosen), parent=parent, directories=directories, files=files
    )


def validate_workspace(workspace_path: str, active_file: str) -> tuple[Path, Path]:
    cwd = Path(workspace_path).expanduser().resolve()
    if not cwd.is_dir():
        raise ValidationFailed(f"workspace is not a directory: {workspace_path}")
    if cwd == Path(cwd.anchor):
        raise ValidationFailed("filesystem root is too broad for a Write workspace")
    roots = allowed_roots()
    if not any(cwd.is_relative_to(root) for root in roots):
        raise ValidationFailed(
            "workspace is outside PROTONEO_WRITE_ROOTS "
            "(defaults to the current user's home directory)"
        )
    selected = cwd / active_file
    if selected.is_symlink():
        raise ValidationFailed("active_file must not be a symlink")
    target = selected.resolve()
    if not target.is_relative_to(cwd) or not target.is_file():
        raise ValidationFailed("active_file must be an existing file inside the workspace")
    if target.suffix.lower() == ".pdf":
        raise ValidationFailed("a PDF review needs an editable manuscript file to use Write")
    if target.suffix.lower() not in _MANUSCRIPT_SUFFIXES:
        raise ValidationFailed(
            "active_file must be a text manuscript "
            "(.md, .tex, .bib, .txt, .rst, .qmd, .typ)"
        )
    return cwd, target


def file_sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def snapshot(cwd: Path) -> dict[str, str]:
    """Bounded text snapshot so diffs show only this turn, including preexisting edits."""
    files: dict[str, str] = {}
    total = 0
    for root, dirs, names in os.walk(cwd):
        dirs[:] = sorted(
            d for d in dirs if d not in _SKIP_DIRS and (not d.startswith(".") or d in _PROJECT_DIRS)
        )
        for name in sorted(names):
            path = Path(root) / name
            if path.suffix.lower() not in _TEXT_SUFFIXES or path.is_symlink():
                continue
            if len(files) >= _MAX_FILES:
                raise ValidationFailed("workspace has too many manuscript files to snapshot")
            size = path.stat().st_size
            if size > _MAX_FILE_BYTES:
                raise ValidationFailed(f"{path.relative_to(cwd)} exceeds the 8 MB text file limit")
            total += size
            if total > _MAX_BYTES:
                raise ValidationFailed("workspace manuscript files exceed the 32 MB diff limit")
            content = path.read_bytes()
            if len(content) > _MAX_FILE_BYTES or b"\0" in content:
                raise ValidationFailed(f"{path.relative_to(cwd)} is too large or binary")
            try:
                files[str(path.relative_to(cwd))] = content.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValidationFailed(f"{path.relative_to(cwd)} is not UTF-8 text") from exc
    return files


def diff(before: dict[str, str], after: dict[str, str]) -> str:
    parts: list[str] = []
    total = 0
    for path in sorted(before.keys() | after.keys()):
        old, new = before.get(path, ""), after.get(path, "")
        if old == new:
            continue
        for line in difflib.unified_diff(
            old.splitlines(keepends=True), new.splitlines(keepends=True),
            fromfile=f"a/{path}", tofile=f"b/{path}",
        ):
            total += len(line.encode("utf-8"))
            if total > _MAX_DIFF_BYTES:
                raise ValidationFailed("manuscript diff exceeds the 12 MB limit")
            parts.append(line)
    return "".join(parts)


def changed_files(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(
        path for path in before.keys() | after.keys() if before.get(path) != after.get(path)
    )
