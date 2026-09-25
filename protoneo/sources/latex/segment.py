"""Structural segmentation of a resolved LaTeX project into spans (S2.11, D-21).

The document body is scanned line by line. A block never crosses a blank
line or a file boundary, so every span has one ``file`` and a contiguous
``line_start``..``line_end`` range in it (1-based, inclusive). Kinds:

* ``heading``: ``\\part`` to ``\\subparagraph`` (starred too), the
  ``\\title``, ``Abstract`` and ``References``. Text carries ``#`` markers
  like Markdown headings, so outlines and prompt renderings work unchanged.
* ``paragraph``: text blocks, converted to plain text (``text.Converter``).
* ``equation``: display math, kept as LaTeX.
* ``table`` and ``figure``: the caption plus the environment body (table
  rows as ``| a | b |``, graphics as ``[graphic: path]``).
* ``list``: one span per ``\\item``. ``code``: verbatim-like environments.
* ``reference``: ``\\bibitem`` entries, else the ``.bbl`` next to the main
  file, else the ``.bib`` files the project names.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from protoneo.core.spec import Locator
from protoneo.sources.latex.archive import LatexProject
from protoneo.sources.latex.bib import bibitem_text, parse_bib
from protoneo.sources.latex.resolve import COMMENT_LINE, find_main, inline, strip_comments
from protoneo.sources.latex.text import Converter, braced, collect_macros
from protoneo.sources.segment import Segment

__all__ = ["parse_project"]

_LEVELS = {
    "part": 0, "chapter": 1, "section": 2, "subsection": 3,
    "subsubsection": 4, "paragraph": 5, "subparagraph": 6,
}  # fmt: skip
_HEADING_RE = re.compile(
    r"^\s*\\(part|chapter|section|subsection|subsubsection|paragraph|subparagraph)"
    r"(?![A-Za-z@])\*?\s*(?:\[[^\]]*\])?\s*(?=\{)"
)
_TITLE_RE = re.compile(r"^\s*\\title\s*(?:\[[^\]]*\])?\s*(?=\{)")
_BEGIN_RE = re.compile(r"^\s*\\begin\{([^}]+)\}")
_END_ONLY_RE = re.compile(r"^\s*\\end\{[^}]+\}\s*$")
_BIBCMD_RE = re.compile(r"\\(bibliography|addbibresource)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
_PRINTBIB_RE = re.compile(r"^\s*\\(bibliography|printbibliography)(?![A-Za-z@])")
_CAPTION_RE = re.compile(r"\\caption\*?\s*(?:\[[^\]]*\])?(?=\s*\{)")
_GRAPHIC_RE = re.compile(r"\\includegraphics\*?\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
_TABULAR_RE = re.compile(
    r"\\begin\{(tabular\*?|tabularx|tabulary|longtable|array)\}(\s*\[[^\]]*\])?"
)
_ROW_SPLIT_RE = re.compile(r"\\\\(?:\s*\[[^\]]*\])?")
_RULE_RE = re.compile(
    r"\\(?:hline|toprule|midrule|bottomrule|endhead|endfirsthead|endfoot|endlastfoot)(?![A-Za-z])"
    r"|\\(?:cline|cmidrule)\s*(?:\([^)]*\))?\s*\{[^}]*\}"
)
_CELL_RE = re.compile(r"(?<!\\)&")
_ITEM_RE = re.compile(r"^\s*\\item(?![A-Za-z@])")

_EQUATION_ENVS = frozenset(
    f"{name}{star}"
    for name in ("equation", "align", "gather", "multline", "eqnarray", "flalign", "alignat")
    for star in ("", "*")
) | {"displaymath", "math", "dmath"}
_CODE_ENVS = frozenset({"verbatim", "verbatim*", "Verbatim", "lstlisting", "minted",
                        "algorithm", "algorithmic", "algorithm2e"})  # fmt: skip
_TABLE_ENVS = frozenset({"table", "table*", "sidewaystable"})
_FIGURE_ENVS = frozenset({"figure", "figure*", "wrapfigure", "sidewaysfigure"})
_TABULAR_ENVS = frozenset({"tabular", "tabular*", "tabularx", "tabulary", "longtable"})
_LIST_ENVS = frozenset({"itemize", "enumerate", "description"})
_FLOAT_ENVS = _TABLE_ENVS | _FIGURE_ENVS | _TABULAR_ENVS
_BLOCK_ENVS = (
    _EQUATION_ENVS | _CODE_ENVS | _FLOAT_ENVS | _LIST_ENVS | {"comment", "thebibliography"}
)
_BIBITEM_LINE_RE = re.compile(r"^\s*\\bibitem(?![A-Za-z@])")
_NESTED_LIST_RE = re.compile(r"\\(begin|end)\{(?:itemize|enumerate|description)\}")


def _tabular_rows(raw: str, conv: Converter) -> list[str]:
    match = _TABULAR_RE.search(raw)
    if match is None:
        return []
    pos = match.end()
    for _ in range(2 if match.group(1) in ("tabular*", "tabularx", "tabulary") else 1):
        group = braced(raw, pos)
        pos = group[1] if group else pos
    end = raw.find(f"\\end{{{match.group(1)}}}", pos)
    rows = []
    for row in _ROW_SPLIT_RE.split(raw[pos : end if end >= 0 else len(raw)]):
        row = _RULE_RE.sub("", row).strip()
        if row:
            rows.append("| " + " | ".join(conv.to_text(c) for c in _CELL_RE.split(row)) + " |")
    return rows


def _captions(raw: str, conv: Converter) -> list[str]:
    out = []
    for match in _CAPTION_RE.finditer(raw):
        group = braced(raw, match.end())
        if group is not None:
            out.append(conv.to_text(group[0]))
    return [c for c in out if c]


def _float_text(env: str, raw: str, conv: Converter) -> tuple[str, str]:
    """``(kind, text)`` for a table, figure or bare tabular block."""
    captions = _captions(raw, conv)
    kind = "figure" if env in _FIGURE_ENVS else "table"
    label = "Figure" if kind == "figure" else "Table"
    parts = [f"{label}: {' '.join(captions)}"] if captions else []
    if kind == "table":
        parts += _tabular_rows(raw, conv)
    else:
        parts += [f"[graphic: {g.strip()}]" for g in _GRAPHIC_RE.findall(raw)]
        body = conv.to_text(_TABULAR_RE.sub("", raw))
        if body and not captions:
            parts.append(body)
    if not parts:
        # A malformed float (for example an unclosed caption) keeps its text rather than vanishing.
        parts.append(conv.to_text(raw))
    return kind, "\n".join(parts)


class _Walker:
    """Scans the resolved lines of the body and appends segments in reading order."""

    def __init__(self, lines: list[str], origins: list[tuple[str, int]], conv: Converter) -> None:
        self.lines = lines
        self.origins = origins
        self.conv = conv
        self.out: list[Segment] = []
        self.stack: list[tuple[int, str]] = []
        self.offset = 0
        self.min_level = 2
        self.limit = len(lines)
        self.bib_hook: Callable[[int], None] = lambda _i: None

    # Locators and sections

    def locator(self, start: int, end: int) -> Locator:
        """Locator of lines ``[start, end)``, clipped to the file of the first line."""
        file, first = self.origins[start]
        last = first
        for i in range(start, end):
            if self.origins[i][0] == file and self.lines[i].strip() not in ("", COMMENT_LINE):
                last = max(last, self.origins[i][1])
        path = [title for _, title in self.stack]
        return Locator(file=file, line_start=first, line_end=last, section_path=path)

    def depth(self, level: int) -> int:
        return max(1, min(6, level - self.min_level + 1 + self.offset))

    def heading(self, depth: int, title: str, start: int, end: int) -> None:
        while self.stack and self.stack[-1][0] >= depth:
            self.stack.pop()
        self.stack.append((depth, title))
        self.add("heading", f"{'#' * depth} {title}", start, end)

    def add(self, kind: str, text: str, start: int, end: int) -> None:
        if text.strip():
            self.out.append(Segment(kind=kind, text=text, locator=self.locator(start, end)))

    # Block extents

    def joined(self, start: int, end: int) -> str:
        return "\n".join(line for line in self.lines[start:end] if line != COMMENT_LINE)

    def contiguous(self, i: int) -> bool:
        """Whether line ``i`` continues line ``i - 1`` in the same file."""
        (f0, l0), (f1, l1) = self.origins[i - 1], self.origins[i]
        return f0 == f1 and l1 in (l0, l0 + 1)

    def env_end(self, start: int, env: str) -> int:
        """Index after the line that closes ``env`` opened on line ``start``."""
        begin, end, depth = f"\\begin{{{env}}}", f"\\end{{{env}}}", 0
        for i in range(start, self.limit):
            depth += self.lines[i].count(begin) - self.lines[i].count(end)
            if depth <= 0:
                return i + 1
        return self.limit

    def until(self, start: int, closer: str, skip_first: str = "") -> int:
        """Index after the first line from ``start`` containing ``closer``."""
        first = self.lines[start].split(skip_first, 1)[-1] if skip_first else self.lines[start]
        if closer in first:
            return start + 1
        for i in range(start + 1, self.limit):
            if closer in self.lines[i]:
                return i + 1
        return self.limit

    def starts_block(self, line: str) -> bool:
        s = line.lstrip()
        return bool(
            _HEADING_RE.match(line)
            or s.startswith(("\\begin{", "\\end{", "\\[", "$$", "\\item"))
            or _PRINTBIB_RE.match(line)
        )

    # Scanning

    def scan(self, start: int, end: int) -> None:
        i = start
        while i < end:
            i = self.step(i)

    def step(self, i: int) -> int:
        line = self.lines[i]
        stripped = line.strip()
        if not stripped or stripped == COMMENT_LINE or _END_ONLY_RE.match(line):
            return i + 1
        if _HEADING_RE.match(line):
            return self.section(i)
        begin = _BEGIN_RE.match(line)
        if begin is not None:
            return self.environment(i, begin.group(1))
        if stripped.startswith(("\\[", "$$")):
            opener, closer = ("\\[", "\\]") if stripped.startswith("\\[") else ("$$", "$$")
            j = self.until(i, closer, skip_first=opener)
            self.add("equation", self.joined(i, j).strip(), i, j)
            return j
        if _PRINTBIB_RE.match(line):
            self.bib_hook(i)
            return i + 1
        return self.paragraph(i)

    def paragraph(self, i: int, first: str | None = None) -> int:
        j = i + 1
        while (
            j < self.limit
            and self.lines[j].strip()
            and self.contiguous(j)
            and not self.starts_block(self.lines[j])
        ):
            j += 1
        head = self.lines[i] if first is None else first
        self.add("paragraph", self.conv.to_text(head + "\n" + self.joined(i + 1, j)), i, j)
        return j

    def section(self, i: int) -> int:
        match = _HEADING_RE.match(self.lines[i])
        assert match is not None
        depth = self.depth(_LEVELS[match.group(1)])
        window = "\n".join(self.lines[i : min(i + 6, self.limit)])
        group = braced(window, match.end())
        if group is None:
            self.heading(depth, self.lines[i].strip(), i, i + 1)
            return i + 1
        title_latex, pos = group
        stop = i + window[:pos].count("\n") + 1
        self.heading(depth, self.conv.to_text(title_latex), i, stop)
        rest = window[pos:].split("\n", 1)[0]
        if self.conv.to_text(rest):
            return self.paragraph(stop - 1, first=rest)
        return stop

    def environment(self, i: int, env: str) -> int:
        if env == "abstract":
            self.heading(self.depth(self.min_level), "Abstract", i, i + 1)
            return i + 1
        if env not in _BLOCK_ENVS:
            return i + 1
        j = self.env_end(i, env)
        raw = self.joined(i, j)
        if env in _EQUATION_ENVS:
            self.add("equation", raw.strip(), i, j)
        elif env in _CODE_ENVS:
            self.add("code", raw.strip(), i, j)
        elif env in _FLOAT_ENVS:
            kind, text = _float_text(env, raw, self.conv)
            self.add(kind, text, i, j)
        elif env in _LIST_ENVS:
            self.items(i + 1, j - 1, "list", self.list_item)
        elif env == "thebibliography":
            self.heading(self.depth(self.min_level), "References", i, i + 1)
            self.items(i + 1, j - 1, "reference", lambda raw: bibitem_text(raw, self.conv))
        return j

    def list_item(self, raw: str) -> str:
        return "- " + self.conv.to_text(_ITEM_RE.sub("", raw, count=1))

    def items(self, start: int, stop: int, kind: str, render: Callable[[str], str]) -> None:
        """One span per top-level ``\\item`` or ``\\bibitem`` in lines ``[start, stop)``."""
        marker = _ITEM_RE if kind == "list" else _BIBITEM_LINE_RE
        depth, current = 0, None
        for k in range(start, stop):
            if depth == 0 and marker.match(self.lines[k]):
                if current is not None:
                    self.add(kind, render(self.joined(current, k)), current, k)
                current = k
            for m in _NESTED_LIST_RE.finditer(self.lines[k]):
                depth += 1 if m.group(1) == "begin" else -1
        if current is not None:
            self.add(kind, render(self.joined(current, stop)), current, stop)


def _bib_names(lines: list[str], main: str, files: dict[str, str]) -> list[str]:
    base = main.rsplit("/", 1)[0] + "/" if "/" in main else ""
    names: list[str] = []
    for line in lines:
        for match in _BIBCMD_RE.finditer(line):
            for raw in match.group(2).split(","):
                name = raw.strip() if raw.strip().endswith(".bib") else raw.strip() + ".bib"
                found = next((p for p in (base + name, name) if p in files), None)
                if found is not None and found not in names:
                    names.append(found)
    return names


def _scan_bbl(walker: _Walker, path: str, text: str) -> None:
    lines, _ = strip_comments(text)
    sub = _Walker(lines, [(path, n) for n in range(1, len(lines) + 1)], walker.conv)
    sub.stack, sub.min_level, sub.offset = list(walker.stack), walker.min_level, walker.offset
    sub.scan(0, len(lines))
    walker.out.extend(sub.out)


def _add_bib_entries(walker: _Walker, i: int, bibs: list[str], files: dict[str, str]) -> None:
    walker.heading(walker.depth(walker.min_level), "References", i, i + 1)
    path = [title for _, title in walker.stack]
    for name in bibs:
        for entry in parse_bib(files[name], walker.conv):
            locator = Locator(
                file=name, line_start=entry.line_start, line_end=entry.line_end, section_path=path
            )
            walker.out.append(Segment(kind="reference", text=entry.text, locator=locator))


def _install_bib_hook(walker: _Walker, project: LatexProject, main: str, used: list[str]) -> None:
    """Handles ``\\bibliography`` and ``\\printbibliography``: the ``.bbl``, else ``.bib`` files."""
    bbl = main[: -len(".tex")] + ".bbl" if main.lower().endswith(".tex") else ""
    bibs = _bib_names(walker.lines, main, project.files)

    def hook(i: int) -> None:
        if bbl in project.files:
            _scan_bbl(walker, bbl, project.files[bbl])
            used.append(bbl)
        elif bibs:
            _add_bib_entries(walker, i, bibs, project.files)
            used.extend(bibs)

    walker.bib_hook = hook


def _add_title(walker: _Walker, end: int) -> None:
    for i in range(end):
        match = _TITLE_RE.match(walker.lines[i])
        if match is None:
            continue
        window = "\n".join(walker.lines[i : min(i + 6, end)])
        group = braced(window, match.end())
        title = walker.conv.to_text(group[0]) if group is not None else ""
        if group is not None and title:
            walker.heading(1, title, i, i + window[: group[1]].count("\n") + 1)
            walker.offset = 1
        return


def parse_project(project: LatexProject) -> tuple[list[Segment], dict[str, Any]]:
    """Segments of a LaTeX project and the ``latex`` entry of the source meta."""
    main = find_main(project.files)
    resolved = inline(project.files, main)
    lines = resolved.lines
    begin = next((i for i, s in enumerate(lines) if "\\begin{document}" in s), -1)
    end = next(
        (i for i in range(begin + 1, len(lines)) if "\\end{document}" in lines[i]), len(lines)
    )
    conv = Converter(collect_macros("\n".join(lines[: begin if begin >= 0 else end])))
    walker = _Walker(lines, resolved.origins, conv)
    walker.limit = end
    levels = [_LEVELS[m.group(1)] for s in lines[begin + 1 : end] if (m := _HEADING_RE.match(s))]
    walker.min_level = min(levels, default=2)
    used: list[str] = []
    _add_title(walker, end)
    _install_bib_hook(walker, project, main, used)
    walker.scan(begin + 1, end)
    files = list(dict.fromkeys(resolved.included + used))
    meta = {
        "main": main,
        "container": project.container,
        "files": files,
        "unresolved_inputs": resolved.unresolved,
        "input_cycles": resolved.cycles,
        "macro_failures": dict(sorted(conv.failures.items())),
        "assets": project.assets,
        "skipped_members": project.skipped,
    }
    return walker.out, meta
