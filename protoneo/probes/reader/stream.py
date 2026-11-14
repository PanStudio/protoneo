"""Incremental extraction of answer paragraph text from streamed JSON.

The reader answers one JSON object whose ``paragraphs[i].text`` strings are
what a person reads. ``ParagraphStream.feed`` takes raw content chunks as the
model emits them and returns the decoded characters of those strings, tagged
with their paragraph index, so text can stream before the object is complete.
The top-level ``unstated`` string is collected whole: ``take_unstated`` hands
it over once it closes, so a refusal with no paragraphs can show early too.
It tracks only the container path and string escapes; validation happens on
the full text once the call ends. ``items`` names the top-level array read:
``events`` reads a participant's turn the same way.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["ParagraphStream"]

_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", '"': '"', "\\": "\\", "/": "/"}


@dataclass
class _Frame:
    array: bool
    key: str | None = None
    index: int = 0
    awaiting_value: bool = False


class ParagraphStream:
    """Feeds JSON text; returns ``(paragraph, text)`` pieces of ``paragraphs[i].text``."""

    def __init__(self, items: str = "paragraphs") -> None:
        self._items = items
        self.roots = 0
        """Top-level containers begun. A second one means the model started over."""
        self._stack: list[_Frame] = []
        self._in_string = False
        self._is_key = False
        self._escape: str | None = None
        self._high: int | None = None
        self._key: list[str] = []
        self._capture: int | None = None
        self._out: list[tuple[int, str]] = []
        self._unstated: list[str] | None = None
        self._closed_unstated: str | None = None

    def feed(self, chunk: str) -> list[tuple[int, str]]:
        self._out = []
        for char in chunk:
            if self._in_string:
                self._string_char(char)
            else:
                self._structural(char)
        return _merge(self._out)

    def take_unstated(self) -> str | None:
        """The top-level ``unstated`` string if it closed since the last call, else None."""
        closed, self._closed_unstated = self._closed_unstated, None
        return closed

    def _emit(self, char: str) -> None:
        if self._is_key:
            self._key.append(char)
        elif self._capture is not None:
            self._out.append((self._capture, char))
        elif self._unstated is not None:
            self._unstated.append(char)

    def _string_char(self, char: str) -> None:
        if self._escape is not None:
            self._escaped(char)
        elif char == "\\":
            self._escape = ""
        elif char == '"':
            self._in_string = False
            if self._is_key and self._stack:
                self._stack[-1].key = "".join(self._key)
            if self._unstated is not None:
                self._closed_unstated = "".join(self._unstated)
            self._capture = self._unstated = None
        else:
            self._emit(char)

    def _escaped(self, char: str) -> None:
        escape = self._escape or ""
        if escape == "":
            if char == "u":
                self._escape = "u"
                return
            self._escape = None
            self._emit(_ESCAPES.get(char, char))
            return
        escape += char
        if len(escape) < 5:
            self._escape = escape
            return
        self._escape = None
        try:
            code = int(escape[1:], 16)
        except ValueError:
            code = 0xFFFD
        if 0xD800 <= code < 0xDC00:
            self._high = code
            return
        if 0xDC00 <= code < 0xE000 and self._high is not None:
            code = 0x10000 + ((self._high - 0xD800) << 10) + (code - 0xDC00)
        self._high = None
        self._emit(chr(code))

    def _structural(self, char: str) -> None:
        top = self._stack[-1] if self._stack else None
        if char == '"':
            self._start_string(top)
        elif char in "{[":
            self.roots += not self._stack
            self._stack.append(_Frame(array=char == "["))
        elif char in "}]":
            if self._stack:
                self._stack.pop()
        elif char == ":" and top is not None and not top.array:
            top.awaiting_value = True
        elif char == "," and top is not None:
            if top.array:
                top.index += 1
            else:
                top.key, top.awaiting_value = None, False

    def _start_string(self, top: _Frame | None) -> None:
        self._in_string = True
        self._is_key = top is not None and not top.array and not top.awaiting_value
        self._key = []
        self._capture = self._unstated = None
        if self._is_key:
            return
        if len(self._stack) == 1 and top is not None and not top.array:
            if top.key == "unstated":
                self._unstated = []
            return
        if len(self._stack) != 3:
            return
        root, items, item = self._stack
        if (
            not root.array and root.key == self._items and items.array
            and not item.array and item.key == "text"
        ):  # fmt: skip
            self._capture = items.index


def _merge(pieces: list[tuple[int, str]]) -> list[tuple[int, str]]:
    merged: list[tuple[int, list[str]]] = []
    for index, char in pieces:
        if merged and merged[-1][0] == index:
            merged[-1][1].append(char)
        else:
            merged.append((index, [char]))
    return [(index, "".join(chars)) for index, chars in merged]
