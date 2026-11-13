"""Integrity checks at intake: AI-assisted writing and internally inconsistent numbers.

``ai_writing`` scores how likely it is that AI generated or substantially edited the
prose, 0-100, with a confidence. An AI-use statement in the paper decides it: a stated
use for the text gives a high-confidence score, a stated use for code or method is
reported but says nothing about the prose. Without a statement only style evidence
remains, and style is weak evidence: careful authors edit model output, and plain or
non-native human prose can look formulaic. So a style-only score stays at or below
``STYLE_CEILING`` and its confidence is never high. The markers are the ones current
models overuse (signposting cadence, a stock vocabulary, uniform sentence length,
semicolon and colon elaboration), not the transition words human academic English
uses as much (furthermore, moreover, comprehensive).

``consistency`` finds numbers the paper states differently in different places: a
count that drifts beyond its own rounding (375k jobs here, 395k jobs there), and an
abstract number that never appears in the rest of the paper. Each is a lead for the
panel to confirm against the source, never a verdict.

Both report beside the review and change no decision.
"""

from __future__ import annotations

import re
import statistics
from collections.abc import Iterable
from dataclasses import dataclass

from apps.review.intake.metadata import PaperMetadata
from protoneo.sdk import Span

__all__ = ["STYLE_CEILING", "StyleEvidence", "ai_writing", "consistency", "style_evidence"]

STYLE_CEILING = 70
"""The highest AI-writing score style evidence alone can give."""

_MIN_WORDS = 1500
"""Below this much prose the style features are noise."""

_PROSE_KINDS = frozenset({"paragraph", "list", "text"})
_DISCLOSURE_SECTION = re.compile(r"acknowledg|disclos|\bAI\b|generative|use of (?:AI|LLM)", re.I)
_TOOL = re.compile(
    r"\b(?:generative AI|gen-?AI|AI[- ](?:assist\w*|tools?|writing|generated|based tools?)|"
    r"ChatGPT|GPT-?\s?\d[\w.]*|OpenAI(?: Codex)?|Codex|(?:GitHub )?Copilot|Claude|Gemini|"
    r"Grammarly|DeepL|Llama|Mistral|Qwen|DeepSeek|Perplexity)\b",
    re.I,
)
_LLM = re.compile(r"\b(?:large language models?|LLMs?)\b", re.I)
_USE = re.compile(
    r"\b(?:assist\w*|help(?:ed)? (?:with|us|in)|draft\w*|polish\w*|edit(?:ed|ing)?|proofread\w*|"
    r"refin\w*|rewrit\w*|rephras\w*|debug\w*|AI[- ]generated|(?:written|generated|produced) "
    r"(?:with|by|using))\b",
    re.I,
)
_NO_USE = re.compile(
    r"\b(?:no|not|never|without|did not use|were not used|rather than)\b[^.;]{0,50}"
    r"\b(?:generative AI|AI|LLMs?|ChatGPT|language models?)\b",
    re.I,
)
_ACCOUNTABILITY = re.compile(
    r"(?:the )?authors? (?:have |has )?(?:reviewed|verified|checked|edited|take|takes|hold|"
    r"holds|are|is|remain)[^.;]*",
    re.I,
)
_SCOPES = (
    ("text", re.compile(
        r"writ|draft|edit|polish|proofread|\btext\b|prose|manuscript|grammar|language|"
        r"abstract|sections?\b|rephras|rewrit|summar", re.I)),
    ("code", re.compile(r"\bcode\b|debug|programm|script|implement", re.I)),
    ("method", re.compile(r"prompt|literature|analys|experiment|\bdata\b|figure|evidence", re.I)),
)  # fmt: skip
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\[])")

_VOCAB = re.compile(
    r"\b(?:delv(?:e|es|ing)|tapestry|intricac\w*|intricate|pivotal|seamless(?:ly)?|showcas\w*|"
    r"underscor\w*|multifaceted|realm|holistic(?:ally)?|meticulous(?:ly)?|commendabl\w*|"
    r"noteworthy|ever-evolving|game-?changer|groundbreaking|unwavering|testament to|"
    r"paves? the way|paving the way|plays? an? (?:crucial|key|pivotal|vital) role|"
    r"it is worth noting|navigat\w* the complexit\w*|in the realm of|a deep dive|"
    r"stands? as a|serves? as a (?:testament|cornerstone))\b",
    re.I,
)
_SIGNPOST = re.compile(
    r"(?:^|(?<=[.!?]\s))(?:Takeaway|Key takeaway|In summary|In short|Overall|Taken together|"
    r"Together, these|Crucially|Importantly|Notably|Put simply|Simply put|In other words|"
    r"The upshot|The (?:key|main|central|clearest|core|broader) (?:insight|takeaway|lesson|"
    r"message|point|implication)|(?:Two|Three|Four|Five|Several) (?:lessons|observations|"
    r"takeaways|implications) (?:follow|emerge|stand out)|Where the \w+ goes|"
    r"This (?:matters|is important) because)\b"
)
_ELABORATION = re.compile(r";|\w: [a-z]")
_WORD = re.compile(r"\b[\w'-]+\b")


@dataclass(frozen=True)
class StyleEvidence:
    """Style features of the prose, each per 1000 words except ``sentence_cv``."""

    words: int
    vocabulary: float
    signposts: float
    elaboration: float
    sentence_cv: float
    signals: tuple[float, ...]
    """Each feature mapped to 0 (typical human academic prose) .. 1 (typical model prose)."""

    @property
    def score(self) -> float:
        weights = (0.35, 0.3, 0.2, 0.15)
        return sum(w * s for w, s in zip(weights, self.signals, strict=True))

    @property
    def agreeing(self) -> int:
        return sum(1 for s in self.signals if s >= 0.6)


def _ramp(value: float, human: float, model: float) -> float:
    """``value`` placed between the human and the model reference level, clipped to 0..1."""
    return max(0.0, min(1.0, (value - human) / (model - human)))


def _normalize(text: str) -> str:
    """Undo the parser's spaced numbers ("0 . 76", "3 . 4 ×") and spaced superscripts."""
    text = re.sub(r"(\d)\s+\.\s+(\d)", r"\1.\2", text)
    text = re.sub(r"(?<![\d,])(\d{1,3}) , (\d{3})\b", r"\1,\2", text)
    text = re.sub(r"(\d)\s+(×|%)", r"\1\2", text)
    return re.sub(r"\bR\s?(?:\^\s?)?2\b", "R²", text)


def _in_disclosure(span: Span) -> bool:
    return any(_DISCLOSURE_SECTION.search(p) for p in span.locator.section_path)


def _prose(meta: PaperMetadata) -> list[Span]:
    skip = {s.span_id for s in meta.front_matter}
    return [
        s for s in meta.body
        if s.kind in _PROSE_KINDS and s.span_id not in skip and not _in_disclosure(s)
    ]  # fmt: skip


def style_evidence(spans: Iterable[Span]) -> StyleEvidence:
    text = _normalize(" ".join(s.text for s in spans))
    words = len(_WORD.findall(text))
    per_k = 1000 / max(words, 1)
    lengths = [n for x in _SENTENCE.split(text) if (n := len(x.split())) >= 3]
    cv = statistics.pstdev(lengths) / statistics.mean(lengths) if len(lengths) > 1 else 0.6
    vocabulary = len(_VOCAB.findall(text)) * per_k
    signposts = len(_SIGNPOST.findall(text)) * per_k
    elaboration = len(_ELABORATION.findall(text)) * per_k
    signals = (
        _ramp(vocabulary, 0.1, 1.2),
        _ramp(signposts, 0.15, 0.9),
        _ramp(elaboration, 3.0, 12.0),
        _ramp(-cv, -0.65, -0.4),
    )
    return StyleEvidence(
        words=words, vocabulary=round(vocabulary, 2), signposts=round(signposts, 2),
        elaboration=round(elaboration, 1), sentence_cv=round(cv, 2), signals=signals,
    )  # fmt: skip


@dataclass(frozen=True)
class Disclosure:
    span: Span
    match: re.Match[str]
    scopes: tuple[str, ...]
    denies: bool


def _disclosures(meta: PaperMetadata) -> list[Disclosure]:
    out = []
    for span in meta.body:
        if span.kind in ("heading", "table", "figure", "equation", "code"):
            continue
        section = _in_disclosure(span)
        for sentence in _SENTENCE.split(span.text):
            tool = _TOOL.search(sentence) or (_LLM.search(sentence) if section else None)
            if tool is None:
                continue
            denies = bool(_NO_USE.search(sentence))
            if not (denies or _USE.search(sentence)):
                continue
            if not (
                section
                or denies
                or re.search(
                    r"\bwith the (?:help|assistance) of\b|"
                    r"\bwere (?:developed|written|drafted|edited)\b",
                    sentence,
                    re.I,
                )
            ):
                # Outside an acknowledgment, only an explicit authoring phrase counts, so a
                # paper about LLMs that "used GPT-4 to predict" is not a disclosure.
                if not re.search(r"\bAI[- ]assist|\bgenerative AI\b", sentence, re.I):
                    continue
            core = _ACCOUNTABILITY.sub("", sentence)
            scopes = tuple(name for name, p in _SCOPES if p.search(core))
            at = re.search(re.escape(tool.group(0)), span.text)
            out.append(Disclosure(span, at or tool, scopes, denies))
    # A paper that marks each section "AI assistance [1]" repeats one statement; the
    # scoped statements say what it covers, so the bare markers add nothing beside them.
    if any(d.scopes for d in out):
        out = [d for d in out if d.scopes or d.denies]
    return out[:1] + [d for d in out[1:] if d.scopes or d.denies] if out else out


def _style_spans(prose: list[Span], shown: int = 3) -> list[tuple[Span, list[str]]]:
    """The prose spans densest in style markers, with the markers each contains."""
    scored = []
    for span in prose:
        text = _normalize(span.text)
        hits = [m.group(0) for p in (_VOCAB, _SIGNPOST) for m in p.finditer(text)]
        if len(hits) >= 2:
            scored.append((len(hits) / max(len(text.split()), 1), span, hits))
    scored.sort(key=lambda t: -t[0])
    return [(span, hits) for _, span, hits in scored[:shown]]


@dataclass(frozen=True)
class AiWriting:
    score: int
    confidence: str
    detail: str
    warn: bool
    disclosures: list[Disclosure]
    style: StyleEvidence
    style_spans: list[tuple[Span, list[str]]]


def ai_writing(meta: PaperMetadata) -> AiWriting:
    prose = _prose(meta)
    style = style_evidence(prose)
    disclosures = _disclosures(meta)
    used = [d for d in disclosures if not d.denies]
    scopes = sorted({s for d in used for s in d.scopes})
    style_score = round(5 + (STYLE_CEILING - 5) * style.score)
    features = (
        f"style signals {style.agreeing} of 4 (markers {style.vocabulary}/1k words, "
        f"signposts {style.signposts}/1k, semicolon and colon elaboration "
        f"{style.elaboration}/1k, sentence-length variation {style.sentence_cv}) "
        f"over {style.words} words of prose"
    )
    if "text" in scopes:
        score, confidence = max(90, style_score), "high"
        lead = f"the authors state AI assisted the text ({', '.join(scopes)})"
    elif used:
        score = style_score
        confidence = "medium" if style.agreeing >= 3 and style.words >= 4000 else "low"
        lead = (
            f"the authors state AI use for {', '.join(scopes) or 'an unspecified purpose'}, "
            "not for the text; the score rests on style alone"
        )
    else:
        score = style_score
        confidence = "medium" if style.agreeing >= 3 and style.words >= 4000 else "low"
        denied = any(d.denies for d in disclosures)
        lead = (
            "the authors state they did not use AI" if denied
            else "no AI-use statement found"
        ) + "; the score rests on style alone"  # fmt: skip
    if style.words < _MIN_WORDS and "text" not in scopes:
        confidence = "low"
    caveat = (
        "" if confidence == "high"
        else ". Style cannot rule AI use in or out: edited model output reads as human, and "
        "plain human prose can read as formulaic"
    )  # fmt: skip
    detail = (
        f"AI-writing likelihood {score}/100 ({confidence} confidence): {lead}; {features}{caveat}"
    )
    warn = "text" in scopes or score >= 55
    return AiWriting(
        score=score, confidence=confidence, detail=detail, warn=warn, disclosures=disclosures,
        style=style, style_spans=_style_spans(prose) if warn and "text" not in scopes else [],
    )  # fmt: skip


# Consistency

_COUNT = re.compile(
    r"(?<![\w.,/-])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s?([kKM])?\s+([a-z][a-z-]{2,})"
    r"(?:\s+([a-z][a-z-]{2,}))?(?!\s*(?:/|per\b))"
)
_STOP = frozenset(
    "the and for with from that this are was were per than each over into across out "
    "times more less fewer about which while when where after before between versus "
    "against compared under through within during among since until".split()
)
_ABSTRACT_NUMBER = re.compile(
    r"(?<![\w.])(\d+(?:\.\d+)?)\s?(%|×|x\b|ns\b|µs\b|us\b|ms\b|GB/s|GB\b|TB\b|MB\b|"
    r"W\b|nodes\b|GPUs\b|cores\b)"
)
_MIN_COUNT = 100
_MAX_DRIFT = 0.08
_SKIP_COUNT_KINDS = frozenset({"table", "figure", "equation", "code", "heading"})


@dataclass(frozen=True)
class Mismatch:
    spans: tuple[Span, Span]
    matches: tuple[re.Match[str], re.Match[str]]
    note: str


def _value(number: str, suffix: str | None) -> tuple[float, float]:
    """The value and its precision: the last stated digit, so "24,000" is 24 thousand
    to the thousand and "394,448" is exact."""
    scale = {"k": 1e3, "K": 1e3, "M": 1e6}.get(suffix or "", 1.0)
    plain = number.replace(",", "")
    if "." in plain:
        unit = 10.0 ** -len(plain.split(".")[1])
    else:
        unit = 10.0 ** (len(plain) - len(plain.rstrip("0"))) if plain.strip("0") else 1.0
    return float(plain) * scale, unit * scale


def _singular(word: str) -> str:
    return word[:-1] if word.endswith("s") and not word.endswith("ss") else word


def _count_drift(spans: list[Span]) -> list[Mismatch]:
    """One count stated with two values that differ by more than their rounding, by
    at most ``_MAX_DRIFT``: the same quantity reported twice, not two quantities."""
    seen: dict[tuple[str, ...], dict[float, tuple[float, Span, re.Match[str]]]] = {}
    for span in spans:
        if span.kind in _SKIP_COUNT_KINDS:
            continue
        text = _normalize(span.text)
        for m in _COUNT.finditer(text):
            first, second = m.group(3), m.group(4)
            if first in _STOP:
                continue
            key: tuple[str, ...] = (
                (first, _singular(second))
                if second and second not in _STOP
                else (_singular(first),)
            )
            value, unit = _value(m.group(1), m.group(2))
            if value < _MIN_COUNT:
                continue
            seen.setdefault(key, {}).setdefault(value, (unit, span, m))
    out = []
    for phrase, values in seen.items():
        ordered = sorted(values)
        for lo, hi in zip(ordered, ordered[1:], strict=False):
            (ulo, slo, mlo), (uhi, shi, mhi) = values[lo], values[hi]
            if hi - lo > max(ulo, uhi) and (hi - lo) / hi <= _MAX_DRIFT:
                note = (
                    f"'{' '.join(phrase)}' stated as {mlo.group(1)}{mlo.group(2) or ''} and "
                    f"{mhi.group(1)}{mhi.group(2) or ''}"
                )
                out.append(Mismatch((slo, shi), (mlo, mhi), note))
    return out


def _abstract_orphans(meta: PaperMetadata, spans: list[Span]) -> list[tuple[Span, re.Match[str]]]:
    """Numbers with a unit in the abstract that appear nowhere else in the paper."""
    abstract = [s for s in meta.abstract if s.kind != "heading"]
    ids = {s.span_id for s in meta.abstract}
    rest = _normalize(" ".join(s.text for s in spans if s.span_id not in ids)).replace(",", "")
    out = []
    for span in abstract:
        for m in _ABSTRACT_NUMBER.finditer(_normalize(span.text)):
            if not re.search(rf"(?<![\d.]){re.escape(m.group(1))}(?![\d])", rest):
                out.append((span, m))
    return out


@dataclass(frozen=True)
class Consistency:
    drift: list[Mismatch]
    orphans: list[tuple[Span, re.Match[str]]]

    @property
    def count(self) -> int:
        return len(self.drift) + len(self.orphans)


def consistency(meta: PaperMetadata) -> Consistency:
    return Consistency(_count_drift(meta.body), _abstract_orphans(meta, meta.body))
