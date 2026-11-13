"""Document anatomy read from spans: title, front matter, abstract, sections, references.

Works on the spans of any source format. PDF spans carry pages, Markdown spans
character ranges and LaTeX spans file lines; every format carries the heading
trail in ``section_path``, which is what places a span in the references. LaTeX
bibliography entries arrive as ``reference`` spans. Ported from
``protoneo/knowledge/metadata.py``, which read one flat string and so could not
say where anything was.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from protoneo.core.spec import Span

__all__ = [
    "DocumentAnatomy", "Reference", "extract_metadata", "is_reference_heading", "unspace_numbers",
]  # fmt: skip

_REF_HEADING = re.compile(
    r"^\s*#*\s*(?:[\dIVXivx]+\.?\s+)?(?:references|bibliography|works cited|literature cited)"
    r"\s*$",
    re.I,
)
_ABSTRACT = re.compile(r"^\s*#*\s*abstract\b", re.I)
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_DOI = re.compile(r"\b10\.\d{4,9}/\S+|\bdoi\s*:|\bdoi\.org\b", re.I)
_URL = re.compile(r"https?:\s*//|\bwww\.\S+|\barxiv:\s*\d{4}\.\d{4,5}", re.I)
_ET_AL = re.compile(r"\bet\s+al\b", re.I)
_FINISHED = re.compile(r"[.)\]]\s*$|/\S*$|\.\w+$")
_STARTS_LIKE_ENTRY = re.compile(
    r"^\s*(?:-{2,}|—|\[\d+\]|\d+\.|[A-Z][\w'`´¨-]*[,.]|[A-Z]\.\s?[A-Z])"
)
_NUMBERED = re.compile(r"\n(?=\s*\[\d+\]\s)")
_NOT_ENTRY = re.compile(r"^\s*(?:copyright|©|\d+\s)", re.I)
_CITE = re.compile(r"\[(\d+(?:\s*[,–-]\s*\d+)*)\]")
_SKIP_KINDS = frozenset({"heading", "footnote", "caption", "table", "figure", "equation", "code"})
_WORD = re.compile(r"\b[\w'-]+\b")


@dataclass(frozen=True)
class Reference:
    """One bibliography entry. ``span_ids`` holds its first span and any continuation
    (an entry broken across a page or column)."""

    span_ids: tuple[str, ...]
    text: str
    page: int | None

    @property
    def span_id(self) -> str:
        return self.span_ids[0]

    @property
    def has_link(self) -> bool:
        """A DOI, a URL or an arXiv identifier: something that resolves to the work."""
        return bool(_DOI.search(self.text) or _URL.search(self.text))

    @property
    def abbreviates_names(self) -> bool:
        return bool(_ET_AL.search(self.text))


@dataclass(frozen=True)
class DocumentAnatomy:
    title: str
    title_span: Span | None
    front_matter: list[Span]
    """Spans between the title and the abstract or first section: the byline."""
    abstract: list[Span]
    headings: list[Span]
    body: list[Span]
    """Every span outside the references, in order: what counts toward a page limit."""
    reference_spans: list[Span]
    references: list[Reference]
    citation_markers: list[tuple[str, str]] = field(default_factory=list)
    """``(span_id, marker)`` for each bracketed citation in the body."""

    @property
    def words(self) -> int:
        """Words outside the references, headings excluded."""
        return sum(len(_WORD.findall(s.text)) for s in self.body if s.kind != "heading")

    @property
    def reference_words(self) -> int:
        return sum(len(_WORD.findall(r.text)) for r in self.references)


def is_reference_heading(text: str) -> bool:
    return bool(_REF_HEADING.match(text.strip()))


def _in_references(span: Span) -> bool:
    if span.kind == "reference":
        return True
    if span.kind == "heading" and is_reference_heading(span.text):
        return True
    return any(is_reference_heading(p) for p in span.locator.section_path)


def extract_metadata(spans: list[Span]) -> DocumentAnatomy:
    ordered = sorted(spans, key=lambda s: s.seq)
    refs = [s for s in ordered if _in_references(s)]
    body = [s for s in ordered if not _in_references(s)]
    title = next((s for s in body if s.kind == "heading"), None)
    front, abstract = _front(body, title)
    markers = [(s.span_id, m.group(0)) for s in body for m in _CITE.finditer(s.text)]
    return DocumentAnatomy(
        title=_heading_text(title.text) if title else "",
        title_span=title, front_matter=front, abstract=abstract,
        headings=[s for s in ordered if s.kind == "heading"], body=body,
        reference_spans=refs, references=_entries(refs), citation_markers=markers,
    )  # fmt: skip


def _heading_text(text: str) -> str:
    return re.sub(r"^#+\s*", "", text.strip())


def _front(body: list[Span], title: Span | None) -> tuple[list[Span], list[Span]]:
    """The byline after the title, and the abstract spans."""
    start = 0 if title is None else body.index(title) + 1
    front: list[Span] = []
    abstract: list[Span] = []
    for span in body[start:]:
        if _ABSTRACT.match(span.text) or (
            span.kind == "heading" and _ABSTRACT.match(_heading_text(span.text))
        ):
            abstract.append(span)
            break
        if span.kind == "heading":
            break
        front.append(span)
    if abstract and abstract[0].kind == "heading":
        nxt = body.index(abstract[0]) + 1
        abstract += [s for s in body[nxt : nxt + 1] if s.kind != "heading"]
    if not abstract and len(front) > 3:
        # No abstract marker: anything past the first few spans is body text.
        front = front[:3]
    return front, abstract


def _entries(refs: list[Span]) -> list[Reference]:
    """Reference entries. List and LaTeX reference spans are one entry each; a paragraph
    span may hold several numbered entries, or continue the last entry when it does not
    start like one. A span also continues the last entry when the parser switched span
    kind or page after an entry left unfinished (a page break inside an entry)."""
    out: list[Reference] = []
    last_kind, last_page = "", None
    for span in refs:
        text = span.text.strip()
        if span.kind in _SKIP_KINDS or len(text) < 20 or _NOT_ENTRY.match(text):
            continue
        moved = span.kind != last_kind or span.locator.page != last_page
        broken = bool(out) and moved and not _FINISHED.search(out[-1].text)
        last_kind, last_page = span.kind, span.locator.page
        loose = span.kind not in ("list", "reference")
        if out and (broken or (loose and not _STARTS_LIKE_ENTRY.match(text))):
            last = out[-1]
            out[-1] = Reference(last.span_ids + (span.span_id,), f"{last.text} {text}", last.page)
            continue
        for piece in _NUMBERED.split(text) if loose else [text]:
            piece = piece.strip()
            if len(piece) >= 20 and (not loose or _YEAR.search(piece) or _ET_AL.search(piece)):
                out.append(Reference((span.span_id,), piece, span.locator.page))
    return out


def unspace_numbers(text: str) -> str:
    """Undo the PDF parser's spaced numbers ("0 . 76", "2 , 398", "3 . 4 ×") and "R 2"."""
    text = re.sub(r"(\d)\s+\.\s+(\d)", r"\1.\2", text)
    text = re.sub(r"(?<![\d,])(\d{1,3}) , (\d{3})\b", r"\1,\2", text)
    text = re.sub(r"(\d)\s+(×|%)", r"\1\2", text)
    return re.sub(r"\bR\s?(?:\^\s?)?2\b", "R²", text)
