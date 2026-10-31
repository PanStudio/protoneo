"""Linklings offline review files: parse the question layout and fill one submission's block.

A Linklings offline file holds a preamble and one block per submission, each opened by
``<<NEW REVIEW>>``. Lines inside ``<< >>`` are questions or identifying information and
must not change. Lines starting with ``//`` are comments. A choice is selected by removing
the ``//`` from exactly one option line, a confirmation by uncommenting its single line,
and a text answer goes on the blank lines under its question. Filling edits answer lines
only and keeps the file's own line endings, so the upload parses as the venue expects.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "Block",
    "FieldKind",
    "Fill",
    "LinklingsError",
    "Question",
    "annotate",
    "fill",
    "parse",
    "resolve_option",
]

NEW_REVIEW = "<<NEW REVIEW>>"
QUESTIONS = "<<REVIEW QUESTIONS>>"
_SUBMISSION = re.compile(r"^<<\s*submission reviewed:\s*\(([^)]+)\)\s*(.*?)\s*>>\s*$", re.I)
_REQUIRED = re.compile(r"\s*\(required\)\s*$", re.I)
_LEADING_TOKEN = re.compile(r"^\s*([0-9A-Za-z]+)[.:)\s]")

FieldKind = Literal["choice", "text", "confirm"]


class LinklingsError(ValueError):
    """The file or an answer does not fit the Linklings layout. The message names the spot."""


@dataclass(frozen=True)
class Question:
    title: str
    required: bool
    instructions: str
    start: int
    """Index of the first header line, in file lines."""
    end: int
    """Index of the header line holding ``>>``."""
    stop: int
    """Index of the first line after the answer region."""
    options: tuple[str, ...]
    """Non-blank answer-region lines without a leading ``//``, in order."""


@dataclass(frozen=True)
class Block:
    submission: str | None
    title: str | None
    start: int
    stop: int
    questions: tuple[Question, ...]

    def question(self, title: str) -> Question:
        key = _norm(title)
        for q in self.questions:
            if _norm(q.title) == key:
                return q
        raise LinklingsError(f"question {title!r} not found in the block of {self.submission}")


@dataclass(frozen=True)
class Fill:
    question: str
    kind: FieldKind
    value: str | bool
    """Option text for a choice, Markdown for a text answer, a flag for a confirmation."""


def parse(text: str) -> list[Block]:
    """Every review block of a Linklings offline file, in file order."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == NEW_REVIEW]
    blocks: list[Block] = []
    for n, start in enumerate(starts):
        stop = starts[n + 1] if n + 1 < len(starts) else len(lines)
        blocks.append(_block(lines, start, stop))
    if not blocks:
        raise LinklingsError(f"no {NEW_REVIEW} block found; is this a Linklings offline file?")
    return blocks


def block_for(blocks: list[Block], submission: str) -> Block:
    for b in blocks:
        if b.submission is not None and b.submission.lower() == submission.lower():
            return b
    known = ", ".join(b.submission or "?" for b in blocks)
    raise LinklingsError(f"no review block for submission {submission!r}; the file has {known}")


def fill(text: str, submission: str, fills: list[Fill]) -> str:
    """``text`` with the answers in ``fills`` written into ``submission``'s block."""
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    block = block_for(parse(text), submission)
    # Edit from the bottom up so earlier question indexes stay valid.
    targets = sorted(((block.question(f.question), f) for f in fills), key=lambda t: -t[0].start)
    for question, f in targets:
        region = lines[question.end + 1 : question.stop]
        lines[question.end + 1 : question.stop] = _answer(question, f, region)
    trailing = newline if text.endswith(("\n", "\r\n")) else ""
    return newline.join(lines) + trailing


def annotate(text: str, submission: str, comments: list[str], *, tag: str) -> str:
    """``text`` with ``comments`` right under ``submission``'s ``<<NEW REVIEW>>`` line.

    Earlier comment lines that start with ``// <tag>`` are replaced, so re-exporting
    a filled file does not pile up notes. Every comment must start with ``//``.
    """
    if any(not c.startswith("//") for c in comments):
        raise LinklingsError("annotations must be // comment lines")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    block = block_for(parse(text), submission)
    mark = f"// {tag}"
    head = [ln for ln in lines[block.start + 1 : block.stop] if not ln.startswith(mark)]
    lines[block.start + 1 : block.stop] = [*comments, *head]
    trailing = newline if text.endswith(("\n", "\r\n")) else ""
    return newline.join(lines) + trailing


def resolve_option(options: tuple[str, ...] | list[str], wanted: str) -> str:
    """The option ``wanted`` names: its exact text, its leading token such as ``3`` or ``No``,
    or its label such as ``Expert``. Raises when nothing or several options match."""
    key = _norm(wanted)
    exact = [o for o in options if _norm(o) == key]
    if exact:
        return exact[0]
    for pick in (_token, _label):
        found = [o for o in options if pick(o) == key]
        if len(found) == 1:
            return found[0]
        if found:
            raise LinklingsError(f"{wanted!r} matches {len(found)} of the options {list(options)}")
    raise LinklingsError(f"{wanted!r} matches none of the options {list(options)}")


def _token(option: str) -> str | None:
    """The leading number or word: ``3`` of ``3. BORDERLINE: ...``, ``No`` of ``No (...)``."""
    m = _LEADING_TOKEN.match(option)
    return _norm(m[1]) if m else None


def _label(option: str) -> str:
    """The name after the number: ``BORDERLINE`` of ``3. BORDERLINE: ...``."""
    body = re.sub(r"^\s*[0-9]+[.)]\s*", "", option)
    return _norm(re.split(r"[:(]", body, maxsplit=1)[0])


def _block(lines: list[str], start: int, stop: int) -> Block:
    submission, title = None, None
    for line in lines[start:stop]:
        if m := _SUBMISSION.match(line.strip()):
            submission, title = m[1].strip(), m[2].strip()
            break
    first = next((i for i in range(start, stop) if lines[i].strip() == QUESTIONS), stop)
    headers: list[tuple[int, int]] = []
    i = first + 1
    while i < stop:
        if lines[i].lstrip().startswith("<<"):
            end = i
            while end < stop and ">>" not in lines[end]:
                end += 1
            if end == stop:
                raise LinklingsError(f"question header at line {i + 1} never closes with >>")
            headers.append((i, end))
            i = end + 1
        else:
            i += 1
    questions = []
    for n, (h_start, h_end) in enumerate(headers):
        q_stop = headers[n + 1][0] if n + 1 < len(headers) else stop
        questions.append(_question(lines, h_start, h_end, q_stop))
    return Block(submission, title, start, stop, tuple(questions))


def _question(lines: list[str], start: int, end: int, stop: int) -> Question:
    header = "\n".join(lines[start : end + 1]).strip()
    header = header.removeprefix("<<").removesuffix(">>").strip()
    first, _, rest = header.partition("\n")
    required = bool(_REQUIRED.search(first))
    title = _REQUIRED.sub("", first).strip()
    options = tuple(
        line.strip().removeprefix("//").strip() for line in lines[end + 1 : stop] if line.strip()
    )
    return Question(title, required, rest.strip(), start, end, stop, options)


def _answer(question: Question, f: Fill, region: list[str]) -> list[str]:
    if f.kind == "text":
        return _text_region(region, str(f.value))
    if f.kind == "confirm":
        return [_toggle(line, bool(f.value)) if line.strip() else line for line in region]
    chosen = resolve_option(question.options, str(f.value))
    out = []
    for line in region:
        body = line.strip().removeprefix("//").strip()
        out.append(_toggle(line, _norm(body) == _norm(chosen)) if line.strip() else line)
    return out


def _text_region(region: list[str], text: str) -> list[str]:
    comments = [line for line in region if line.strip().startswith("//")]
    body = [_safe(line.rstrip()) for line in text.strip().splitlines()]
    out = ["", *body, "", ""]
    for c in comments:
        out += [c, "", ""]
    return out


def _toggle(line: str, selected: bool) -> str:
    body = line.strip().removeprefix("//")
    return body if selected else f"//{body}"


def _safe(line: str) -> str:
    """An answer line the Linklings parser reads as answer text, never as a header or comment."""
    stripped = line.lstrip()
    if stripped.startswith("//"):
        line = line.replace("//", "/ /", 1)
    return line.replace("<<", "‹‹").replace(">>", "››")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()
