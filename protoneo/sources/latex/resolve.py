"""Main-file detection and ``\\input``/``\\include``/``\\subfile`` inlining with a source map.

``inline`` produces the project as one list of lines with comments removed,
plus ``origins``: for every output line, the ``(file, line)`` it came from
(1-based). A line that held an ``\\input`` is split around it, so its text
before and after the inlined file maps back to the same line. A line that was
only a comment becomes ``"%"`` rather than an empty line, because a comment
line does not end a LaTeX paragraph. Inputs that do not resolve to a project
file and inputs that would form a cycle are recorded and skipped.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field

from protoneo.core.errors import ValidationFailed

__all__ = [
    "COMMENT_LINE",
    "MAX_DEPTH",
    "LatexMainMissing",
    "Resolved",
    "find_main",
    "inline",
    "strip_comments",
]

MAX_DEPTH = 32
COMMENT_LINE = "%"

_INPUT_RE = re.compile(r"\\(input|include|subfile)(?![A-Za-z@])\s*(?:\{([^{}]*)\}|([^\s{}\\%]+))")
_DOCCLASS_RE = re.compile(r"\\documentclass(?![A-Za-z@])")
_COMMENT_RE = re.compile(r"(?<!\\)(?:\\\\)*%")
_VERBATIM_BEGIN_RE = re.compile(r"\\begin\{(verbatim\*?|Verbatim|lstlisting|minted)\}")
_BEGIN_DOC_RE = re.compile(r"\\begin\{document\}")
_END_DOC_RE = re.compile(r"\\end\{document\}")


class LatexMainMissing(ValidationFailed):
    type_uri = "urn:protoneo:error:latex-main-missing"
    title = "No LaTeX main file"


@dataclass
class Resolved:
    lines: list[str] = field(default_factory=list)
    origins: list[tuple[str, int]] = field(default_factory=list)
    included: list[str] = field(default_factory=list)
    unresolved: list[dict[str, object]] = field(default_factory=list)
    cycles: list[dict[str, object]] = field(default_factory=list)

    def emit(self, text: str, file: str, line: int) -> None:
        self.lines.append(text)
        self.origins.append((file, line))


def _strip_line(line: str) -> str:
    match = _COMMENT_RE.search(line)
    if match is None:
        return line
    # Keep the escaping backslash pairs before the ``%``; drop the comment itself.
    kept = line[: match.end() - 1]
    return kept.rstrip() if kept.strip() else COMMENT_LINE


def strip_comments(text: str) -> tuple[list[str], set[int]]:
    """Lines with comments removed, and the 0-based indexes of verbatim lines."""
    out: list[str] = []
    verbatim: set[int] = set()
    closer: str | None = None
    for i, line in enumerate(text.split("\n")):
        if closer is not None:
            out.append(line)
            verbatim.add(i)
            if closer in line:
                closer = None
            continue
        stripped = _strip_line(line)
        opened = _VERBATIM_BEGIN_RE.search(stripped)
        if opened is not None and f"\\end{{{opened.group(1)}}}" not in stripped[opened.end() :]:
            closer = f"\\end{{{opened.group(1)}}}"
        out.append(stripped)
    return out, verbatim


def find_main(files: dict[str, str]) -> str:
    """The ``.tex`` file with ``\\documentclass``: ``main.tex`` first, then the shallowest."""
    candidates = [
        path
        for path, text in files.items()
        if path.lower().endswith(".tex")
        and any(_DOCCLASS_RE.search(line) for line in strip_comments(text)[0])
    ]
    if not candidates:
        tex = [path for path in files if path.lower().endswith(".tex")]
        if len(files) == 1 and tex:
            return tex[0]
        raise LatexMainMissing("no .tex file with \\documentclass in the project")
    return min(candidates, key=lambda p: (posixpath.basename(p) != "main.tex", p.count("/"), p))


def _candidates(target: str, current: str, main: str) -> list[str]:
    names = [target] if target.lower().endswith(".tex") else [target + ".tex", target]
    bases = dict.fromkeys([posixpath.dirname(main), posixpath.dirname(current), ""])
    out = []
    for base in bases:
        for name in names:
            path = posixpath.normpath(posixpath.join(base, name))
            if not path.startswith("../") and not posixpath.isabs(path):
                out.append(path)
    return out


def _body_range(lines: list[str]) -> tuple[int, int]:
    """Lines of a subfile between its ``\\begin{document}`` and ``\\end{document}``."""
    start = next((i + 1 for i, s in enumerate(lines) if _BEGIN_DOC_RE.search(s)), 0)
    end = next((i for i in range(start, len(lines)) if _END_DOC_RE.search(lines[i])), len(lines))
    return start, end


class _Inliner:
    def __init__(self, files: dict[str, str], main: str) -> None:
        self.files = files
        self.main = main
        self.out = Resolved()
        self._stripped: dict[str, tuple[list[str], set[int]]] = {}

    def lines_of(self, path: str) -> tuple[list[str], set[int]]:
        if path not in self._stripped:
            self._stripped[path] = strip_comments(self.files[path])
        return self._stripped[path]

    def resolve(self, target: str, current: str) -> str | None:
        return next((p for p in _candidates(target, current, self.main) if p in self.files), None)

    def expand(self, path: str, stack: list[str]) -> None:
        if path not in self.out.included:
            self.out.included.append(path)
        lines, verbatim = self.lines_of(path)
        start, end = (0, len(lines)) if path == self.main else _body_range(lines)
        for i in range(start, end):
            if i in verbatim:
                self.out.emit(lines[i], path, i + 1)
            else:
                self._line(path, i + 1, lines[i], stack)

    def _line(self, path: str, lineno: int, line: str, stack: list[str]) -> None:
        pos = 0
        for match in _INPUT_RE.finditer(line):
            before = line[pos : match.start()]
            if before.strip():
                self.out.emit(before, path, lineno)
            self._include(path, lineno, match, stack)
            pos = match.end()
        rest = line[pos:]
        if pos == 0 or rest.strip():
            self.out.emit(rest, path, lineno)

    def _include(self, path: str, lineno: int, match: re.Match[str], stack: list[str]) -> None:
        command, raw = match.group(1), (match.group(2) or match.group(3) or "").strip()
        target = self.resolve(raw, path) if raw else None
        where = {"file": path, "line": lineno, "command": command, "target": raw}
        if target is None:
            self.out.unresolved.append(where)
        elif target in stack:
            self.out.cycles.append({**where, "chain": [*stack, target]})
        elif len(stack) >= MAX_DEPTH:
            self.out.unresolved.append({**where, "reason": "nesting too deep"})
        else:
            self.expand(target, [*stack, target])


def inline(files: dict[str, str], main: str) -> Resolved:
    """The main file with every resolvable input inlined, recursively and cycle-safe."""
    inliner = _Inliner(files, main)
    inliner.expand(main, [main])
    return inliner.out
