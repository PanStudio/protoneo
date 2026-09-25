"""LaTeX source ingest (S2.11, D-21): parsed with ``pylatexenc``, never compiled or executed."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from protoneo.sources.latex.archive import (
    ZIP_MIME,
    ArchiveTooLarge,
    InvalidArchive,
    LatexProject,
    UnsafeArchive,
    decode_text,
    latex_files,
    load_project,
    read_zip,
)
from protoneo.sources.latex.resolve import LatexMainMissing, find_main
from protoneo.sources.latex.segment import parse_project
from protoneo.sources.segment import Segment

__all__ = [
    "ZIP_MIME",
    "ArchiveTooLarge",
    "InvalidArchive",
    "LatexMainMissing",
    "UnsafeArchive",
    "is_latex_zip",
    "latex_files",
    "parse_latex",
    "pylatexenc_version",
]


def pylatexenc_version() -> str:
    try:
        return version("pylatexenc")
    except PackageNotFoundError:
        return "unknown"


def is_latex_zip(path: str | Path) -> bool:
    """Whether a zip holds a LaTeX project with a main file. Unsafe archives raise."""
    try:
        project = read_zip(path)
    except InvalidArchive:
        return False
    try:
        find_main(project.files)
    except LatexMainMissing:
        return False
    return True


def parse_latex(
    filename: str, *, path: str | None = None, text: str | None = None
) -> tuple[list[Segment], dict[str, Any]]:
    """Segments and the ``latex`` meta entry for a ``.tex`` file, ``.zip`` archive or text."""
    if path is not None:
        project = load_project(path, filename)
    else:
        name = Path(filename).name or "main.tex"
        project = LatexProject(files={name: decode_text((text or "").encode())}, container="tex")
    return parse_project(project)
