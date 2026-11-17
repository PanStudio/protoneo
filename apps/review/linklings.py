"""Linklings offline review files: the question template for import, and answer filling.

A Linklings offline file holds a preamble and one block per submission, each opened by
``<<NEW REVIEW>>``. Lines inside ``<< >>`` are questions or identifying information and
must not change. Lines starting with ``//`` are comments or options. ``parse_linklings``
reads the question template of the first block for program import, so reviewer identity
and submission abstracts never leave the file. ``parse`` and ``fill`` locate every block
and write answers into one submission's block: a choice by uncommenting one option, a
confirmation by uncommenting its line, a text answer on the blank lines under its question.
Filling edits answer lines only and keeps the file's own line endings.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from protoneo.sdk import ValidationFailed

__all__ = [
    "Block",
    "FormQuestion",
    "LinklingsTemplate",
    "parse_linklings",
    "slug",
    "FieldKind",
    "Fill",
    "LinklingsError",
    "Question",
    "annotate",
    "block_for",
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


class LinklingsError(ValidationFailed):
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
        """The question titled ``title``, with or without its ``(required)`` suffix."""
        key = _norm(_REQUIRED.sub("", title))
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
    lines, ends = _split(text)
    block = block_for(parse(text), submission)
    # Edit from the bottom up so earlier question indexes stay valid.
    targets = sorted(((block.question(f.question), f) for f in fills), key=lambda t: -t[0].start)
    for question, f in targets:
        at = slice(question.end + 1, question.stop)
        region = _answer(question, f, lines[at])
        lines[at], ends[at] = region, _ends(ends, at, len(region), ends[question.end])
    return _join(lines, ends)


def annotate(text: str, submission: str, comments: list[str], *, tag: str) -> str:
    """``text`` with ``comments`` right under ``submission``'s ``<<NEW REVIEW>>`` line.

    Earlier comment lines that start with ``// <tag>`` are replaced, so re-exporting
    a filled file does not pile up notes. Every comment must start with ``//``.
    """
    if any(not c.startswith("//") for c in comments):
        raise LinklingsError("annotations must be // comment lines")
    lines, ends = _split(text)
    block = block_for(parse(text), submission)
    mark = f"// {tag}"
    at = slice(block.start + 1, block.stop)
    kept = [i for i in range(block.start + 1, block.stop) if not lines[i].startswith(mark)]
    eol = ends[block.start] or "\n"
    lines[at] = [*comments, *(lines[i] for i in kept)]
    ends[at] = [eol] * len(comments) + [ends[i] for i in kept]
    return _join(lines, ends)


def _split(text: str) -> tuple[list[str], list[str]]:
    """Each line of ``text`` and its own ending, so a fill keeps CRLF, LF or a mix as found."""
    raw = text.splitlines(keepends=True)
    lines = [ln.splitlines()[0] if ln.splitlines() else "" for ln in raw]
    return lines, [r[len(b) :] for r, b in zip(raw, lines, strict=True)]


def _ends(ends: list[str], at: slice, n: int, eol: str) -> list[str]:
    """Endings for a region rewritten to ``n`` lines: each kept line keeps its own; added
    lines take ``eol``, and a region that ran to an unterminated last line still ends bare."""
    old = ends[at]
    if n == len(old):
        return old
    out = [*old[:n], *[eol or "\n"] * max(0, n - len(old))]
    if old and not old[-1] and at.stop >= len(ends) and out:
        out[-1] = ""
    return out


def _join(lines: list[str], ends: list[str]) -> str:
    return "".join(f"{line}{end}" for line, end in zip(lines, ends, strict=True))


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
    """The answer region with ``f`` written in. A choice or confirmation toggles only option
    lines: the chosen one is uncommented, any other answered one is commented out, and
    every other line, such as the ``//-----`` rule closing a block, stays as it was."""
    if f.kind == "text":
        return _text_region(region, str(f.value))
    options = {_norm(o) for o in question.options if not _RULE.match(o)}
    if f.kind == "confirm":
        chosen = options if f.value is True else set()
    else:
        chosen = {_norm(resolve_option(question.options, str(f.value)))}
    out = []
    for line in region:
        body = _norm(line.strip().removeprefix("//"))
        commented = line.strip().startswith("//")
        if body not in options or commented == (body not in chosen):
            out.append(line)
        else:
            out.append(_toggle(line, body in chosen))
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


# Question template for program import

_RULE = re.compile(r"^-{4,}$")
_ANSWER_GAP = 4


@dataclass(frozen=True)
class FormQuestion:
    question: str
    """The title line exactly as it appears inside ``<< >>``."""
    instructions: str
    kind: str
    required: bool
    options: list[str] = field(default_factory=list)

    @property
    def title(self) -> str:
        return _REQUIRED.sub("", self.question).strip()


@dataclass(frozen=True)
class LinklingsTemplate:
    text: str
    """The question part of the first review block, as ingested for citations."""
    questions: list[FormQuestion]
    guidance: list[str]
    """Comment lines that precede the questions, such as the scale explanations."""


def slug(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
    return s if s and s[0].isalpha() else f"q_{s}"


def parse_linklings(raw: str) -> LinklingsTemplate:
    """The question template of a Linklings offline form. Raises ``ValidationFailed``."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    blocks = text.split(NEW_REVIEW)
    if len(blocks) < 2:
        raise ValidationFailed("not a Linklings offline form: no <<NEW REVIEW>> block")
    block = blocks[1]
    start = block.find(QUESTIONS)
    if start < 0:
        raise ValidationFailed("the first review block has no <<REVIEW QUESTIONS>> line")
    template = block[start + len(QUESTIONS) :].strip("\n")
    items, guidance = _items(template.split("\n"))
    questions = [_template_question(title, body, opts) for title, body, opts in items]
    if questions and questions[-1].kind == "text" and not questions[-1].instructions:
        questions.pop()  # the closing note, such as "Thank you for your review"
    if not questions:
        raise ValidationFailed("the review form has no questions")
    dupes = sorted({q.title for q in questions if [p.title for p in questions].count(q.title) > 1})
    if dupes:
        raise ValidationFailed(f"the review form repeats questions: {dupes}")
    return LinklingsTemplate(text=template.strip() + "\n", questions=questions, guidance=guidance)


def _items(lines: list[str]) -> tuple[list[tuple[str, list[str], list[str]]], list[str]]:
    """``(title, instruction lines, options)`` per ``<< >>`` item, plus leading comments."""
    items: list[tuple[str, list[str], list[str]]] = []
    guidance: list[str] = []
    blank_run, open_item = 0, False
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            blank_run += 1
            # A text question leaves several blank lines to answer in; after them a
            # comment line is free-standing guidance, not an option of that question.
            if blank_run >= _ANSWER_GAP and items and not items[-1][2]:
                open_item = False
        elif line.lstrip().startswith("<<"):
            inner = [line.lstrip()[2:]]
            while not inner[-1].rstrip().endswith(">>") and i + 1 < len(lines):
                i += 1
                inner.append(lines[i].rstrip())
            inner[-1] = inner[-1].rstrip()[:-2]
            parts = [p.strip() for p in inner if p.strip()]
            if parts:
                if items:
                    guidance += _introduces(items[-1][2], parts[0])
                items.append((parts[0], parts[1:], []))
                open_item = True
            blank_run = 0
        elif line.startswith("//"):
            comment = line[2:].strip()
            if comment and not _RULE.match(comment):
                (items[-1][2] if open_item else guidance).append(line[2:].rstrip())
            blank_run = 0
        else:
            blank_run = 0
        i += 1
    return items, guidance


def _introduces(options: list[str], title: str) -> list[str]:
    """Removes and returns the comment lines that introduce the question ``title``: from the
    first that opens with its name, as in "//Overall Merit. Keep the rating consistent". Under
    a text question with a short answer gap they would otherwise read as its option."""
    name = _REQUIRED.sub("", title).strip().lower()
    for k, line in enumerate(options):
        if name and line.strip().lower().startswith(name):
            moved = options[k:]
            del options[k:]
            return moved
    return []


def _template_question(title: str, body: list[str], options: list[str]) -> FormQuestion:
    kind = "choice" if len(options) > 1 else "confirm" if options else "text"
    return FormQuestion(
        question=title,
        instructions=" ".join(body),
        kind=kind,
        required=bool(_REQUIRED.search(title)),
        options=options,
    )
