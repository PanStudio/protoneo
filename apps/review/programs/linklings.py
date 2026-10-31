"""Parse a Linklings offline review form into its question template.

A Linklings file holds one ``<<NEW REVIEW>>`` block per assigned paper, each
with paper-specific header lines and then the same ``<<REVIEW QUESTIONS>>``.
Only the question part of the first block is read, so reviewer identity and
submission abstracts never leave the file. Lines in ``<< >>`` are questions;
``//`` lines after a question are its options. Two or more options make a
choice question, one makes a confirmation, none makes a text question.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from protoneo.sdk import ValidationFailed

__all__ = ["FormQuestion", "LinklingsTemplate", "parse_linklings", "slug"]

_NEW_REVIEW = "<<NEW REVIEW>>"
_QUESTIONS = "<<REVIEW QUESTIONS>>"
_REQUIRED = re.compile(r"\s*\(required\)\s*$", re.I)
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
    blocks = text.split(_NEW_REVIEW)
    if len(blocks) < 2:
        raise ValidationFailed("not a Linklings offline form: no <<NEW REVIEW>> block")
    block = blocks[1]
    start = block.find(_QUESTIONS)
    if start < 0:
        raise ValidationFailed("the first review block has no <<REVIEW QUESTIONS>> line")
    template = block[start + len(_QUESTIONS) :].strip("\n")
    items, guidance = _items(template.split("\n"))
    questions = [_question(title, body, opts) for title, body, opts in items]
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


def _question(title: str, body: list[str], options: list[str]) -> FormQuestion:
    kind = "choice" if len(options) > 1 else "confirm" if options else "text"
    return FormQuestion(
        question=title,
        instructions=" ".join(body),
        kind=kind,
        required=bool(_REQUIRED.search(title)),
        options=options,
    )
