"""Deterministic compliance checks a submission meets before any panel reads it.

The program's ``VenueProfile`` drives every venue check: the page limit (with or
without references), double-blind anonymity, and what each reference must carry.
Every result cites the spans that decided it, or names what is absent, so the
panel and the human see why. Compliance is reported beside the review and never
enters the ledger: it changes no decision (rule 7).

Pages come from PDF page locators. A submission without a paged source (Markdown,
LaTeX alone) gets a word-count estimate instead, marked as one. Ported from
``apps/paper_review/preflight.py``, whose page count divided characters by a
constant and whose findings cited nothing.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from apps.review.intake import integrity
from apps.review.intake.metadata import PaperMetadata, extract_metadata
from apps.review.programs.models import VenueProfile
from protoneo.sdk import Span

__all__ = [
    "CHECKS_VERSION",
    "AiEvidence",
    "AiSignal",
    "FLAGS",
    "WORDS_PER_PAGE",
    "CheckResult",
    "ComplianceResult",
    "Finding",
    "check_compliance",
]

CHECKS_VERSION = 3
"""Bumped when a check is added or changes, so a stored result older than it is rerun."""

WORDS_PER_PAGE = 800
"""Words on a two-column conference page with figures, for sources without pages."""

FLAGS = {
    "page_limit": "over_page_limit",
    "anonymity": "anonymity_leak",
    "references": "incomplete_references",
    "sections": "missing_sections",
}
"""The cohort flag each failed check raises."""

CheckStatus = Literal["pass", "warn", "fail", "not_applicable"]
Confidence = Literal["low", "medium", "high"]

_REQUIRED_SECTIONS = {
    "abstract": re.compile(r"\babstract\b", re.I),
    "introduction": re.compile(r"\bintroduction\b", re.I),
    "conclusion": re.compile(r"\bconclu|\bsummary\b|concluding remarks", re.I),
}
_ANON_MARK = re.compile(r"anonym|omitted|redacted|withheld|blinded", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_INSTITUTION = re.compile(
    r"\b(?:universit\w*|institut\w*|laborator\w*|college|school of|department of|"
    r"inc\.|corporation|research cent(?:er|re))\b",
    re.I,
)
_PERSON = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z]\.)?\s+[A-Z][a-z]+(?:-[A-Z][a-z]+)?\b")
_SELF_CITE = re.compile(
    r"\b(?:(?:in|from|extends?|extending|builds? on|building on) )?our (?:own )?"
    r"(?:previous|prior|earlier|recent|past) (?:work|paper|study|studies|system|results?)\b"
    r"|\bwe (?:have )?(?:previously|earlier|recently) (?:showed|shown|proposed|presented|"
    r"introduced|developed|demonstrated|reported|described)\b"
    r"|\bas we (?:showed|demonstrated|reported|proposed|described) in\s*\[",
    re.I,
)
_ACK_HEADING = re.compile(r"acknowledg", re.I)
_ACK_START = re.compile(r"^\s*\**acknowledge?ments?\**\s*[:.\-]", re.I)
_ACK_IDENTIFYING = re.compile(
    r"\bthank|\bgrateful|\bgrant\b|\baward\b|\bfund(?:ed|ing)\b|\bsupported by\b|\bsponsor|"
    + _INSTITUTION.pattern,
    re.I,
)
_REPO_URL = re.compile(
    r"(?:https?:\s*//)?(?:www\.)?(?:github\.com|gitlab\.com|bitbucket\.org|huggingface\.co|"
    r"zenodo\.org|figshare\.com|[\w-]+\.(?:edu|ac\.[a-z]{2}))[/\w.~%+-]*",
    re.I,
)
_AVAILABILITY = re.compile(
    r"\b(?:our|we)\b[^.]*\b(?:code|implementation|artifact|tool|data|dataset|source|"
    r"release|available|open[- ]sourced?)\b",
    re.I,
)
_ARTIFACT_SECTION = re.compile(r"artifact|availability|reproducib|code and data", re.I)
_FINDINGS_PER_CHECK = 50


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Finding(_Model):
    """The span a check found, with a verbatim quote from it, or a named absence
    when ``span_id`` is None."""

    source_id: str | None = None
    span_id: str | None = None
    page: int | None = None
    quote: str = ""
    note: str


class AiSignal(_Model):
    """One family of AI-typical patterns, measured over the whole paper."""

    name: str
    label: str
    value: float
    unit: str
    strength: float
    """0 at typical human academic prose, 1 at typical model prose."""
    examples: list[str] = []


class AiEvidence(_Model):
    """What the AI-writing estimate rests on. It informs the reviewer; it never scores."""

    disclosed: bool
    """The authors state they used AI for the text, code or method."""
    scopes: list[str] = []
    vendors: list[str] = []
    """The AI vendors the authors name, so the reviewer can weigh cloud models."""
    style_score: int
    signals: list[AiSignal] = []
    sections: int = 0
    recurring_in: int = 0
    """Sections where the patterns are model-typical on their own."""


class CheckResult(_Model):
    check: str
    status: CheckStatus
    detail: str
    findings: list[Finding] = []
    omitted: int = 0
    """Findings past the per-check cap, counted so nothing is dropped silently."""
    score: int | None = None
    """A 0-100 likelihood, for a check that estimates rather than decides (``ai_writing``)."""
    confidence: Confidence | None = None
    ai: AiEvidence | None = None

    @property
    def flag(self) -> str | None:
        return FLAGS.get(self.check) if self.status == "fail" else None


class ComplianceResult(_Model):
    program_id: str
    source_ids: list[str]
    pages: int | None
    """Pages that count toward the limit, from page locators; None without a paged source."""
    words: int
    checks: list[CheckResult]
    version: int = 1
    """``CHECKS_VERSION`` when the checks ran; rows stored before versioning read as 1."""

    @property
    def flags(self) -> list[str]:
        return [f for c in self.checks if (f := c.flag)]

    def check(self, name: str) -> CheckResult:
        return next(c for c in self.checks if c.check == name)


def check_compliance(
    program_id: str, venue: VenueProfile | None, sources: Sequence[tuple[str, list[Span]]]
) -> ComplianceResult:
    """Run every check over ``sources``, ``(source_id, spans)`` with the main one first.

    The first paged source (a PDF) drives the page limit; the text checks read every
    source, so a LaTeX source shipped with its PDF is checked too.
    """
    metas = [(sid, extract_metadata(spans)) for sid, spans in sources]
    paged = next((m for _, m in metas if any(s.locator.page for s in m.body)), None)
    main = paged or metas[0][1]
    checks = [
        _page_limit(venue, main, paged is not None),
        _anonymity(venue, metas),
        _references(venue, metas),
        _sections(main),
        _ai_writing(main),
        _consistency(main),
    ]
    return ComplianceResult(
        program_id=program_id, source_ids=[sid for sid, _ in sources],
        pages=_counted_pages(main, venue)[0] if paged else None, words=main.words,
        checks=checks, version=CHECKS_VERSION,
    )  # fmt: skip


def _finding(span: Span, note: str, match: re.Match[str] | None = None) -> Finding:
    """A finding citing ``span`` with a verbatim quote around ``match`` (or its start)."""
    text = span.text
    lo, hi = (match.start(), match.end()) if match else (0, min(len(text), 160))
    lo, hi = max(0, lo - 60), min(len(text), hi + 60)
    return Finding(
        source_id=span.source_id, span_id=span.span_id, page=span.locator.page,
        quote=text[lo:hi].strip().lstrip("#").strip(), note=note,
    )  # fmt: skip


def _result(
    check: str, detail: str, findings: list[Finding], fail: bool, *, warn: bool = False
) -> CheckResult:
    seen: set[tuple[str, str]] = set()
    unique = []
    for f in findings:
        key = (f.note, re.sub(r"\W+", "", f.quote.lower()))
        if key not in seen:
            seen.add(key)
            unique.append(f)
    return CheckResult(
        check=check, status="fail" if fail else "warn" if warn else "pass", detail=detail,
        findings=unique[:_FINDINGS_PER_CHECK],
        omitted=max(0, len(unique) - _FINDINGS_PER_CHECK),
    )  # fmt: skip


def _na(check: str, detail: str) -> CheckResult:
    return CheckResult(check=check, status="not_applicable", detail=detail)


# Page limit


def _counted_pages(meta: PaperMetadata, venue: VenueProfile | None) -> tuple[int, list[Span]]:
    counted = meta.body + (
        meta.reference_spans if venue and venue.references_count_toward_limit else []
    )
    paged = [s for s in counted if s.locator.page]
    return max((s.locator.page or 0 for s in paged), default=0), paged


def _page_limit(venue: VenueProfile | None, meta: PaperMetadata, paged: bool) -> CheckResult:
    if venue is None or venue.page_limit is None:
        return _na("page_limit", "the program states no page limit")
    limit = venue.page_limit
    refs = "including" if venue.references_count_toward_limit else "excluding"
    if not paged:
        words = meta.words + (meta.reference_words if venue.references_count_toward_limit else 0)
        pages = -(-words // WORDS_PER_PAGE)
        tail = [_finding(meta.body[-1], "last span counted")] if meta.body else []
        detail = (
            f"about {pages} pages estimated from {words} words at {WORDS_PER_PAGE} "
            f"words per page ({refs} references); limit {limit}. No page locators: "
            "this is an estimate"
        )
        return _result("page_limit", detail, tail, pages > limit)
    pages, spans = _counted_pages(meta, venue)
    last = [s for s in spans if s.locator.page == pages][-1:]
    findings = [_finding(s, f"last counted span, page {pages}") for s in last]
    over = [s for s in spans if (s.locator.page or 0) > limit][:1]
    findings += [_finding(s, f"first span past the {limit}-page limit") for s in over]
    detail = f"{pages} pages {refs} references, from page locators; limit {limit}"
    return _result("page_limit", detail, findings, pages > limit)


# Anonymity


def _anonymity(venue: VenueProfile | None, metas: list[tuple[str, PaperMetadata]]) -> CheckResult:
    if venue is None or not venue.double_blind:
        return _na("anonymity", "the program is not double-blind")
    findings: list[Finding] = []
    for _, meta in metas:
        findings += _front_matter(meta)
        findings += _body_leaks(meta.body)
    detail = (
        f"{len(findings)} possible identity leak(s)" if findings
        else "no author names, affiliations, self-citations, identifying acknowledgments "
        "or identifying repository links found"
    )  # fmt: skip
    return _result("anonymity", detail, findings, bool(findings))


def _front_matter(meta: PaperMetadata) -> list[Finding]:
    out = []
    for span in meta.front_matter:
        if _ANON_MARK.search(span.text) or len(span.text) > 400:
            continue
        for pattern, note in (
            (_EMAIL, "email address in the author block"),
            (_INSTITUTION, "affiliation in the author block"),
            (_PERSON, "author name in the author block"),
        ):
            if m := pattern.search(span.text):
                out.append(_finding(span, note, m))
                break
    return out


def _body_leaks(body: Iterable[Span]) -> list[Finding]:
    out = []
    for span in body:
        text = span.text
        if span.kind == "heading":
            continue
        if m := _EMAIL.search(text):
            out.append(_finding(span, "email address", m))
        if m := _SELF_CITE.search(text):
            out.append(_finding(span, "first-person self-citation", m))
        in_ack = any(_ACK_HEADING.search(p) for p in span.locator.section_path)
        if (in_ack or _ACK_START.match(text)) and (m := _ACK_IDENTIFYING.search(text)):
            out.append(_finding(span, "acknowledgment that names people, places or funding", m))
        out += _repo_leaks(span)
    return out


def _repo_leaks(span: Span) -> list[Finding]:
    """A repository or institutional link the authors point to as their own."""
    own = _AVAILABILITY.search(span.text) or any(
        _ARTIFACT_SECTION.search(p) for p in span.locator.section_path
    )
    if not own:
        return []
    return [
        _finding(span, "identifying link to the authors' repository or site", m)
        for m in _REPO_URL.finditer(span.text)
        if not _ANON_MARK.search(m.group(0)) and "/" in m.group(0).split("//")[-1]
    ][:1]


# References


def _references(venue: VenueProfile | None, metas: list[tuple[str, PaperMetadata]]) -> CheckResult:
    if venue is None or not (venue.references_need_link or venue.references_need_all_authors):
        return _na("references", "the program states no requirement for references")
    entries = [r for _, m in metas for r in m.references]
    if not entries:
        absent = Finding(note="no reference list found in any source")
        return _result("references", "no reference entries found", [absent], True)
    spans = {s.span_id: s for _, m in metas for s in m.reference_spans}
    findings = []
    for ref in entries:
        missing = []
        if venue.references_need_link and not ref.has_link:
            missing.append("no DOI or link")
        if venue.references_need_all_authors and ref.abbreviates_authors:
            missing.append("authors abbreviated with et al.")
        if missing:
            span = spans[ref.span_id]
            at = re.search(re.escape(ref.text[:60]), span.text)
            findings.append(_finding(span, "; ".join(missing), at))
    detail = f"{len(findings)} of {len(entries)} reference entries incomplete"
    # Vendor documents and many proceedings have no DOI, so a missing link is for a person to
    # judge. Abbreviated author lists break a stated rule.
    abbreviated = any("et al" in f.note for f in findings)
    return _result("references", detail, findings, abbreviated, warn=bool(findings))


# Sections


def _sections(meta: PaperMetadata) -> CheckResult:
    titles = [(h, h.text) for h in meta.headings]
    titles += [(s, s.text[:40]) for s in meta.abstract]
    found: list[Finding] = []
    missing = []
    for name, pattern in _REQUIRED_SECTIONS.items():
        hit = next((s for s, t in titles if pattern.search(t)), None)
        if hit is None:
            missing.append(name)
        else:
            found.append(_finding(hit, f"{name} section"))
    if not meta.references:
        missing.append("references")
    found += [Finding(note=f"no {name} section found") for name in missing]
    detail = (
        f"missing: {', '.join(missing)}"
        if missing
        else "abstract, introduction, conclusion and references present"
    )
    return _result("sections", detail, found, bool(missing))


# Integrity


def _locate(span: Span, literal: str) -> re.Match[str] | None:
    """``literal`` in the span's raw text, where the parser may have spaced its digits."""
    pattern = r"\s*".join(re.escape(ch) for ch in literal.replace(" ", ""))
    return re.search(pattern, span.text)


def _ai_writing(meta: PaperMetadata) -> CheckResult:
    found = integrity.ai_writing(meta)
    findings = []
    for d in found.disclosures:
        if d.denies:
            note = "statement limiting or denying AI use"
        else:
            note = f"AI-use statement covering {', '.join(d.scopes) or 'an unspecified use'}"
        findings.append(_finding(d.span, note, d.match))
    for span, hits in found.style_spans:
        shown = ", ".join(f"'{h}'" for h in dict.fromkeys(hits))
        findings.append(_finding(span, f"style markers: {shown}", _locate(span, hits[0])))
    result = _result("ai_writing", found.detail, findings, False, warn=found.warn)
    style = found.style
    ai = AiEvidence(
        disclosed=found.disclosed, scopes=list(found.scopes), vendors=list(found.vendors),
        style_score=found.style_score, sections=style.sections, recurring_in=style.recurring_in,
        signals=[
            AiSignal(name=x.name, label=x.label, value=x.value, unit=x.unit,
                     strength=round(x.strength, 2), examples=list(x.examples))
            for x in style.signals
        ],
    )  # fmt: skip
    return result.model_copy(
        update={"score": found.score, "confidence": found.confidence, "ai": ai}
    )


def _consistency(meta: PaperMetadata) -> CheckResult:
    found = integrity.consistency(meta)
    findings = []
    for mismatch in found.drift:
        for span, m in zip(mismatch.spans, mismatch.matches, strict=True):
            findings.append(_finding(span, mismatch.note, _locate(span, m.group(1))))
    for span, m in found.orphans:
        note = f"abstract states {m.group(0)}, which appears nowhere else in the paper"
        findings.append(_finding(span, note, _locate(span, m.group(1))))
    detail = (
        f"{found.count} number(s) stated differently in different places, to confirm "
        "against the source" if found.count
        else "no count stated with two values, and every abstract number recurs in the paper"
    )  # fmt: skip
    return _result("consistency", detail, findings, False, warn=bool(found.count))
