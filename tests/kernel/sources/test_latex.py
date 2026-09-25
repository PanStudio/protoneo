"""LaTeX ingest (S2.11): line-precise locators, ground-truth quotes, cycles, no subprocesses."""

from __future__ import annotations

import os
import re
import subprocess
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
import yaml

from protoneo.core.spec import Span
from protoneo.sources.latex import latex_files
from protoneo.sources.parsers import ParseRequest, parse
from protoneo.sources.segment import assemble
from protoneo.sources.service import SourceService
from protoneo.sources.verify import SpanLookup, normalize, tokens, verify_quote
from protoneo.store import Store

PROJECT = Path(__file__).resolve().parents[2] / "fixtures" / "sources" / "latex_project"
TRUTH = PROJECT / "latex_project.truth.yaml"
# Words that come from expanding \sys and \speedup in main.tex's preamble, and marker names.
EXPANDED = {"tidewell", "3.1x", "cite", "ref", "graphic", "table", "figure", "references"}


def zip_project(target: Path, files: dict[str, str] | None = None) -> Path:
    """The fixture project (or ``files``) as a zip archive at ``target``."""
    members = files or {
        p.relative_to(PROJECT).as_posix(): p.read_text(encoding="utf-8")
        for p in sorted(PROJECT.rglob("*"))
        if p.is_file() and not p.name.endswith(".yaml")
    }
    with zipfile.ZipFile(target, "w") as zf:
        for name, text in members.items():
            zf.writestr(name, text)
    return target


def _parse_spans(archive: Path) -> tuple[list[Span], dict[str, Any]]:
    output = parse(ParseRequest(fmt="latex", filename=archive.name, path=str(archive)))
    spans, _ = assemble("src_tex", output.segments)
    return spans, output.meta["latex"]


def _raw_tokens(file: str, start: int, end: int) -> set[str]:
    lines = (PROJECT / file).read_text(encoding="utf-8").split("\n")[start - 1 : end]
    return set(tokens(normalize(re.sub(r"[{},\\]", " ", " ".join(lines)))))


async def test_fixture_spans_map_to_file_lines(store: Store, counting_parser: Any, tmp_path: Path):
    service = SourceService(store, parse_fn=counting_parser)
    row = await service.ingest_file(zip_project(tmp_path / "project.zip"))
    assert row.status == "ready", row.error
    assert (row.kind, row.mime, row.parser) == ("document", "application/zip", "latex")
    assert row.title == "Tidewell: A Log-Structured Cache for Sensor Streams"
    info = row.meta["latex"]
    assert info["files"] == ["main.tex", "sections/intro.tex", "sections/design.tex", "refs.bib"]
    assert info["unresolved_inputs"] == [] and info["input_cycles"] == []

    spans = await service.spans(row.source_id)
    kinds = Counter(s.kind for s in spans)
    assert {"heading", "paragraph", "equation", "table", "figure", "reference"} <= kinds.keys()
    assert (kinds["equation"], kinds["table"], kinds["figure"], kinds["reference"]) == (1, 1, 1, 2)
    for span in spans:
        loc = span.locator
        assert loc.file in info["files"] and loc.line_start and loc.line_end
        assert loc.line_start <= loc.line_end and loc.section_path
        derived = set(tokens(normalize(span.text))) - EXPANDED
        missing = derived - _raw_tokens(loc.file, loc.line_start, loc.line_end)
        assert not missing, f"{span.span_id} {loc.file}:{loc.line_start}: {missing}"

    by_kind = {s.kind: s for s in spans}
    table = by_kind["table"]
    assert (table.locator.file, table.locator.line_start, table.locator.line_end) == (
        "sections/design.tex", 18, 30,
    )  # fmt: skip
    assert table.locator.section_path[-2:] == ["Design", "Evaluation"]
    assert "| Default flush (5 s) | 41.2 | 13.3 |" in table.text
    assert "\\frac{3600}" in by_kind["equation"].text
    assert "[cite:okafor2022]" in "\n".join(s.text for s in spans)
    assert not any("%" in s.text for s in spans if s.kind == "paragraph")

    files = await latex_files(store, row)
    assert list(files) == info["files"]
    assert files["sections/design.tex"] == (PROJECT / "sections/design.tex").read_text()


def test_truth_quotes_verify_against_latex_spans(tmp_path: Path) -> None:
    truth = yaml.safe_load(TRUTH.read_text(encoding="utf-8"))
    assert truth["source"] == "main.tex" and (PROJECT / truth["source"]).is_file()
    assert "Synthetic fixture" in TRUTH.read_text(encoding="utf-8").splitlines()[0]
    spans, _ = _parse_spans(zip_project(tmp_path / "project.zip"))
    lookup = SpanLookup(spans)
    quotes = [q for item in truth["defects"] + truth["strengths"] for q in item["quotes"]]
    missing = [
        q
        for q in quotes
        if not any(verify_quote(q, s, lookup.neighbors(s)) == "verified" for s in spans)
    ]
    assert not missing


def test_bibliography_hyperlink_is_parsed(tmp_path: Path) -> None:
    files = {
        "main.tex": "\\documentclass{article}\n\\begin{document}\n"
        "Text.\n\\bibliography{refs}\n\\end{document}\n",
        "main.bbl": "\\begin{thebibliography}{1}\n\\bibitem{one}\n"
        "An author. \\href{https://example.org/one}{doi:one}.\n"
        "\\end{thebibliography}\n",
    }
    spans, _ = _parse_spans(zip_project(tmp_path / "links.zip", files))
    references = [s.text for s in spans if s.kind == "reference"]
    assert len(references) == 1
    assert "doi:one <https://example.org/one>" in references[0]


def test_parsing_never_shells_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("LaTeX parsing started a process")

    for name in ("Popen", "run", "call", "check_call", "check_output"):
        monkeypatch.setattr(subprocess, name, refuse)
    for name in ("system", "popen", "execv", "execvp", "spawnv", "posix_spawn"):
        if hasattr(os, name):
            monkeypatch.setattr(os, name, refuse)
    spans, _ = _parse_spans(zip_project(tmp_path / "project.zip"))
    assert len(spans) > 10


def test_input_cycles_and_unresolved_inputs_are_reported(tmp_path: Path) -> None:
    files = {
        "main.tex": "\\documentclass{article}\n\\begin{document}\n\\input{a}\n"
        "% \\input{commented}\n\\input{missing}\nEnd text.\n\\end{document}\n",
        "a.tex": "\\section{A}\nText of a.\n\\input{b}\n",
        "b.tex": "Text of b.\n\\input{a.tex}\n",
    }
    spans, info = _parse_spans(zip_project(tmp_path / "cycle.zip", files))
    assert info["input_cycles"] == [
        {"file": "b.tex", "line": 2, "command": "input", "target": "a.tex",
         "chain": ["main.tex", "a.tex", "b.tex", "a.tex"]},
    ]  # fmt: skip
    assert info["unresolved_inputs"] == [
        {"file": "main.tex", "line": 5, "command": "input", "target": "missing"}
    ]
    assert [(s.locator.file, s.locator.line_start, s.text) for s in spans] == [
        ("a.tex", 1, "# A"),
        ("a.tex", 2, "Text of a."),
        ("b.tex", 1, "Text of b."),
        ("main.tex", 6, "End text."),
    ]


def test_unknown_macros_stay_visible_and_are_recorded(tmp_path: Path) -> None:
    source = tmp_path / "note.tex"
    source.write_text(
        "\\documentclass{article}\n\\newcommand{\\tool}{Brine}\n\\begin{document}\n"
        "\\tool{} uses \\fancyop{x} twice: \\fancyop{y}.\n\\input{other}\n\\end{document}\n"
    )
    output = parse(ParseRequest(fmt="latex", filename=source.name, path=str(source)))
    assert [s.text for s in output.segments] == ["Brine uses \\fancyop{x} twice: \\fancyop{y}."]
    assert output.segments[0].locator.file == "note.tex"
    info = output.meta["latex"]
    assert info["macro_failures"] == {"fancyop": 2}
    assert info["container"] == "tex" and info["unresolved_inputs"][0]["target"] == "other"
