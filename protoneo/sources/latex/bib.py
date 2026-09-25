"""Bibliography entries to reference spans: ``\\bibitem`` blocks and ``.bib`` records.

A ``.bib`` record becomes ``[key] value. value. ...`` with its field values in
file order, converted to plain text. A ``\\bibitem`` becomes ``[key]`` plus
its text. Both keep the line range of the entry in the file that holds it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from protoneo.sources.latex.text import Converter, braced

__all__ = ["BibEntry", "bibitem_text", "parse_bib"]

_ENTRY_RE = re.compile(r"^\s*@([A-Za-z]+)\s*\{\s*([^,\s{}]+)\s*,")
_FIELD_RE = re.compile(r"\s*,?\s*([A-Za-z][\w:-]*)\s*=\s*")
_BIBITEM_RE = re.compile(r"\\bibitem\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
_SKIP_TYPES = frozenset({"comment", "string", "preamble"})


@dataclass(frozen=True)
class BibEntry:
    key: str
    line_start: int
    line_end: int
    text: str


def _value(body: str, pos: int) -> tuple[str, int]:
    """One field value starting at ``pos``: braced, quoted or a bare token."""
    if body.startswith("{", pos):
        group = braced(body, pos)
        if group is not None:
            return group
    if body.startswith('"', pos):
        end = body.find('"', pos + 1)
        end = len(body) if end < 0 else end
        return body[pos + 1 : end], end + 1
    match = re.compile(r"[^,}\s]+").match(body, pos)
    return (match.group(0), match.end()) if match else ("", pos + 1)


def _fields(body: str) -> Iterator[str]:
    pos = 0
    while True:
        match = _FIELD_RE.match(body, pos)
        if match is None:
            return
        value, pos = _value(body, match.end())
        yield value


def _entry_end(lines: list[str], start: int) -> int:
    """Index of the line where the entry opening on ``start`` closes its braces."""
    depth = 0
    for i in range(start, len(lines)):
        for j, ch in enumerate(lines[i]):
            if ch == "\\" or (j and lines[i][j - 1] == "\\"):
                continue
            depth += {"{": 1, "}": -1}.get(ch, 0)
            if depth == 0 and ch == "}":
                return i
    return len(lines) - 1


def parse_bib(text: str, conv: Converter) -> list[BibEntry]:
    """Records of a ``.bib`` file in file order. ``@comment``, ``@string`` and ``@preamble`` are
    skipped."""
    lines = text.split("\n")
    entries: list[BibEntry] = []
    i = 0
    while i < len(lines):
        match = _ENTRY_RE.match(lines[i])
        if match is None:
            i += 1
            continue
        end = _entry_end(lines, i)
        if match.group(1).lower() not in _SKIP_TYPES:
            record = "\n".join(lines[i : end + 1])
            body = record[len(match.group(0)) :]
            values = [conv.to_text(v) for v in _fields(body)]
            key = match.group(2)
            text_values = ". ".join(v.rstrip(".") for v in values if v)
            entries.append(BibEntry(key, i + 1, end + 1, f"[{key}] {text_values}"))
        i = end + 1
    return entries


def bibitem_text(latex: str, conv: Converter) -> str:
    """``[key] text`` for a ``\\bibitem`` block, or plain text when it has no key."""
    match = _BIBITEM_RE.search(latex)
    if match is None:
        return conv.to_text(latex)
    rest = conv.to_text(latex[match.end() :])
    return f"[{match.group(1).strip()}] {rest}".strip()
