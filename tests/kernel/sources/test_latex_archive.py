"""LaTeX archive guards (S2.11, D-21): unsafe member paths, symlinks and size caps."""

from __future__ import annotations

import io
import stat
import zipfile
from pathlib import Path
from typing import Any

import pytest

from protoneo.sources.latex import ArchiveTooLarge, UnsafeArchive
from protoneo.sources.latex.archive import MAX_MEMBERS, read_zip
from protoneo.sources.parsers import UnsupportedFormat, detect_format
from protoneo.sources.service import SourceService
from protoneo.store import Store

MAIN = "\\documentclass{article}\n\\begin{document}\nHello.\n\\end{document}\n"


def _zip(members: dict[str, str], symlink: str | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in members.items():
            zf.writestr(name, text)
        if symlink is not None:
            info = zipfile.ZipInfo(symlink)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(info, "/etc/passwd")
    return buf.getvalue()


@pytest.mark.parametrize(
    ("members", "symlink"),
    [
        ({"main.tex": MAIN, "../evil.tex": "x"}, None),
        ({"main.tex": MAIN, "sub/../../evil.tex": "x"}, None),
        ({"main.tex": MAIN, "/abs/evil.tex": "x"}, None),
        ({"main.tex": MAIN, "C:\\evil.tex": "x"}, None),
        ({"main.tex": MAIN}, "link.tex"),
    ],
    ids=["dotdot", "nested-dotdot", "absolute", "drive", "symlink"],
)
async def test_unsafe_archives_are_rejected(
    members: dict[str, str], symlink: str | None, tmp_path: Path, store: Store
) -> None:
    data = _zip(members, symlink)
    with pytest.raises(UnsafeArchive):
        read_zip(data)
    archive = tmp_path / "project.zip"
    archive.write_bytes(data)
    with pytest.raises(UnsafeArchive):
        await SourceService(store).ingest_file(archive)


def _refuse_open(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("a member was read before the caps were checked")

    monkeypatch.setattr(zipfile.ZipFile, "open", refuse)


def test_member_count_cap_rejects_before_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    data = _zip({"main.tex": MAIN} | {f"f{i}.tex": "" for i in range(MAX_MEMBERS)})
    _refuse_open(monkeypatch)
    with pytest.raises(ArchiveTooLarge):
        read_zip(data)


def test_size_cap_rejects_before_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    data = _zip({"main.tex": MAIN, "big.tex": "x" * 5000})
    _refuse_open(monkeypatch)
    with pytest.raises(ArchiveTooLarge):
        read_zip(data, max_bytes=4000)


def test_zip_is_latex_only_with_a_main_file(tmp_path: Path) -> None:
    project = tmp_path / "project.zip"
    project.write_bytes(_zip({"src/main.tex": MAIN, "src/logo.png": "", "run.sh": "rm -rf /"}))
    assert detect_format(project.name, path=project) == "latex"
    loaded = read_zip(project)
    assert list(loaded.files) == ["src/main.tex"]
    assert (loaded.assets, loaded.skipped) == (["src/logo.png"], ["run.sh"])
    other = tmp_path / "data.zip"
    other.write_bytes(_zip({"notes.md": "# Notes"}))
    with pytest.raises(UnsupportedFormat):
        detect_format(other.name, path=other)
