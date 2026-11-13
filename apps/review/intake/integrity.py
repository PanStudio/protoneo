"""Integrity checks at intake: AI-assisted writing and internally inconsistent numbers.

``ai_writing`` scores how likely it is that AI generated or substantially edited the
prose, 0-100, with a confidence. An AI-use statement that covers the text decides it:
a high-confidence score, with the vendors the authors name. A stated use for code or
method is reported but says nothing about the prose. Otherwise the score rests on
recurrence: a person reaches for a semicolon, a "rather than" or an active sentence
some of the time; a model does it in every section. So each pattern family (stock
vocabulary and phrases, signposts, semicolon and colon elaboration, "not X but Y"
contrast, participial tails, a low passive-voice share, uniform sentence length) is
measured as a rate over the whole paper, placed between a human and a model reference
level, and the weighted result is discounted when the patterns sit in a few sections
only. Style is still circumstantial (careful authors edit model output; plain or
non-native prose can look formulaic), so a style-only score stays at or below
``STYLE_CEILING`` and reaches high confidence only when most families agree across
most sections of a long paper.

The score never lowers a criterion. It tells the reviewer what the authors already
shared with AI vendors, which is what makes a cloud model a defensible reviewing aid.

``consistency`` finds numbers the paper states differently in different places: a
count that drifts beyond its own rounding (375k jobs here, 395k jobs there), and an
abstract number that never appears in the rest of the paper. Each is a lead for the
panel to confirm against the source, never a verdict.

Both report beside the review and change no decision.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from apps.review.intake.metadata import PaperMetadata
from protoneo.sdk import Span

__all__ = [
    "STYLE_CEILING", "AiWriting", "Signal", "StyleEvidence", "ai_writing", "consistency",
    "style_evidence",
]  # fmt: skip

STYLE_CEILING = 85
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

_SIGNPOST = re.compile(
    r"(?:^|(?<=[.!?]\s))(?:Takeaway|Key takeaway|In summary|In short|Overall|Taken together|"
    r"Together, these|Crucially|Importantly|Notably|Put simply|Simply put|In other words|"
    r"The upshot|The (?:key|main|central|clearest|core|broader) (?:insight|takeaway|lesson|"
    r"message|point|implication|question)|(?:Two|Three|Four|Five|Several) (?:lessons|"
    r"observations|takeaways|implications) (?:follow|emerge|stand out)|Where the \w+ goes|"
    r"This (?:matters|is important) because)\b"
)
_FAMILIES: tuple[tuple[str, str, re.Pattern[str], float, float, float], ...] = (
    # name, what it counts, pattern, human level and model level per 1000 words, weight
    ("vocabulary", "words models overuse", re.compile(
        r"\b(?:delv(?:e|es|ing)|tapestry|intricac\w*|intricate|pivotal|seamless(?:ly)?|"
        r"showcas\w*|underscor\w*|multifaceted|realm|holistic(?:ally)?|meticulous(?:ly)?|"
        r"noteworthy|groundbreaking|unwavering|crucial(?:ly)?|notably|furthermore|moreover|"
        r"additionally|comprehensive(?:ly)?|robust(?:ly|ness)?|leverag\w*|facilitat\w*|"
        r"enhanc\w*|utiliz\w*|streamlin\w*|foster\w*|nuanced?|essentially|genuine(?:ly)?|"
        r"explicit(?:ly)?|concrete(?:ly)?|precisely|ultimately|effectively|substantial(?:ly)?)\b",
        re.I), 2.0, 7.0, 0.12),
    ("stock_phrases", "stock phrases", re.compile(
        r"\b(?:plays? an? (?:crucial|key|pivotal|vital|central) role|it is (?:worth|important "
        r"to) not(?:e|ing)|in the realm of|paves? the way|paving the way|a testament to|sheds? "
        r"light on|a wide (?:range|variety) of|in this regard|serves? as an? |not only\b[^.]{1,60}"
        r"\bbut also|navigat\w* the complexit\w*|a deep dive|at its core|in essence|the "
        r"landscape of|first-class|end to end|by design|in practice)\b", re.I), 0.3, 1.5, 0.08),
    ("signposts", "signposting openers", _SIGNPOST, 0.15, 0.9, 0.1),
    ("elaboration", "semicolons and colon reveals", re.compile(r";|\w: [a-z]"), 3.0, 12.0, 0.2),
    ("contrast", "'not X but Y' framing", re.compile(
        r"\b(?:not|never)\b[^.;:]{1,60}?,?\s+but\b|\bnot (?:just|only|merely|simply)\b|"
        r", not (?:a |an |the )?[a-z]|\brather than\b"), 0.8, 3.0, 0.18),
    ("participial_tails", "', enabling …' sentence tails", re.compile(
        r", (?:making|ensuring|allowing|enabling|leaving|giving|yielding|letting|turning|"
        r"providing|keeping|highlighting|underscoring|reflecting)\b"), 0.2, 1.5, 0.08),
)  # fmt: skip
_PASSIVE = re.compile(
    r"\b(?:is|are|was|were|be|been|being)\s+(?:\w+ly\s+)?\w+(?:ed|en|wn|lt|ught|ade|one)\b", re.I
)
_WORD = re.compile(r"\b[\w'-]+\b")
_SECTION_WORDS = 150
"""A section shorter than this says nothing about whether the patterns recur in it."""
_SECTION_BAR = 0.3


@dataclass(frozen=True)
class Signal:
    """One family of AI-typical patterns, measured over the whole paper."""

    name: str
    label: str
    value: float
    unit: str
    strength: float
    """0 at typical human academic prose, 1 at typical model prose."""
    examples: tuple[str, ...] = ()
    """The instances that recur most, with their counts."""


@dataclass(frozen=True)
class StyleEvidence:
    words: int
    signals: tuple[Signal, ...]
    sections: int
    """Sections long enough to measure."""
    recurring_in: int
    """Of those, the sections where the patterns are model-typical on their own."""

    @property
    def spread(self) -> float:
        return self.recurring_in / self.sections if self.sections else 0.0

    @property
    def score(self) -> float:
        """The weighted signal strength, discounted when the patterns sit in a few
        sections: a person keeps no single habit in every section; a model does."""
        base = sum(_WEIGHTS[s.name] * s.strength for s in self.signals)
        return base * (0.7 + 0.3 * self.spread)

    @property
    def agreeing(self) -> int:
        return sum(1 for s in self.signals if s.strength >= 0.6)


_WEIGHTS = {name: w for name, *_, w in _FAMILIES} | {
    "voice": 0.16, "uniformity": 0.08,
}  # fmt: skip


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


def _top(matches: Iterable[str], shown: int = 3) -> tuple[str, ...]:
    counts = Counter(m.strip().lower() for m in matches)
    return tuple(f"'{m}' ×{n}" for m, n in counts.most_common(shown) if n >= 2)


def _signals(text: str) -> tuple[int, list[Signal]]:
    words = _WORD.findall(text)
    per_k = 1000 / max(len(words), 1)
    out = []
    for name, label, pattern, human, model, _ in _FAMILIES:
        found = [m.group(0) for m in pattern.finditer(text)]
        rate = len(found) * per_k
        examples = () if name == "elaboration" else _top(found)
        out.append(Signal(name, label, round(rate, 2), "per 1k words",
                          _ramp(rate, human, model), examples))  # fmt: skip
    sentences = [x for x in _SENTENCE.split(text) if len(x.split()) >= 4]
    passive = sum(1 for x in sentences if _PASSIVE.search(x)) / max(len(sentences), 1)
    out.append(Signal("voice", "passive-voice share of sentences", round(passive, 2),
                      "share", _ramp(-passive, -0.25, -0.1)))  # fmt: skip
    lengths = [len(x.split()) for x in sentences]
    cv = statistics.pstdev(lengths) / statistics.mean(lengths) if len(lengths) > 1 else 0.6
    out.append(Signal("uniformity", "sentence-length variation", round(cv, 2), "coefficient",
                      _ramp(-cv, -0.65, -0.4)))  # fmt: skip
    return len(words), out


def _section(span: Span) -> str:
    path = span.locator.section_path
    return path[1] if len(path) > 1 else path[0] if path else ""


def style_evidence(spans: Iterable[Span]) -> StyleEvidence:
    spans = list(spans)
    words, signals = _signals(_normalize(" ".join(s.text for s in spans)))
    by_section: dict[str, list[str]] = {}
    for span in spans:
        by_section.setdefault(_section(span), []).append(_normalize(span.text))
    measured = recurring = 0
    for texts in by_section.values():
        text = " ".join(texts)
        if len(text.split()) < _SECTION_WORDS:
            continue
        measured += 1
        _, local = _signals(text)
        # Section-level rates are noisy, so a section counts at a lower bar than the paper.
        if sum(_WEIGHTS[s.name] * s.strength for s in local) >= _SECTION_BAR:
            recurring += 1
    return StyleEvidence(words, tuple(signals), measured, recurring)


@dataclass(frozen=True)
class Disclosure:
    span: Span
    match: re.Match[str]
    scopes: tuple[str, ...]
    denies: bool
    vendors: tuple[str, ...]


_VENDORS = (
    ("OpenAI", re.compile(r"\b(?:OpenAI|ChatGPT|GPT-?\s?\d|Codex)\b", re.I)),
    ("Anthropic", re.compile(r"\b(?:Anthropic|Claude)\b", re.I)),
    ("Google", re.compile(r"\b(?:Google|Gemini|Bard)\b", re.I)),
    ("GitHub", re.compile(r"\bCopilot\b", re.I)),
    ("Meta", re.compile(r"\bLlama\b", re.I)),
    ("Mistral", re.compile(r"\bMistral\b", re.I)),
    ("Alibaba", re.compile(r"\bQwen\b", re.I)),
    ("DeepSeek", re.compile(r"\bDeepSeek\b", re.I)),
    ("Grammarly", re.compile(r"\bGrammarly\b", re.I)),
    ("DeepL", re.compile(r"\bDeepL\b", re.I)),
    ("Perplexity", re.compile(r"\bPerplexity\b", re.I)),
)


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
            vendors = tuple(v for v, p in _VENDORS if p.search(sentence))
            out.append(Disclosure(span, at or tool, scopes, denies, vendors))
    # A paper that marks each section "AI assistance [1]" repeats one statement; the
    # scoped statements say what it covers, so the bare markers add nothing beside them.
    if any(d.scopes for d in out):
        out = [d for d in out if d.scopes or d.denies]
    return out[:1] + [d for d in out[1:] if d.scopes or d.denies] if out else out


def _style_spans(prose: list[Span], shown: int = 3) -> list[tuple[Span, list[str]]]:
    """The prose spans densest in AI-typical patterns, with the patterns each contains."""
    patterns = [p for name, _, p, *_ in _FAMILIES if name != "elaboration"]
    scored = []
    for span in prose:
        text = _normalize(span.text)
        hits = [m.group(0).strip(" ,") for p in patterns for m in p.finditer(text)]
        if len(hits) >= 3:
            scored.append((len(hits) / max(len(text.split()), 1), span, hits))
    scored.sort(key=lambda t: -t[0])
    return [(span, hits) for _, span, hits in scored[:shown]]


@dataclass(frozen=True)
class AiWriting:
    score: int
    confidence: str
    detail: str
    warn: bool
    disclosed: bool
    """The authors state they used AI for something (the text, code or method)."""
    scopes: tuple[str, ...]
    vendors: tuple[str, ...]
    disclosures: list[Disclosure]
    style: StyleEvidence
    style_score: int
    style_spans: list[tuple[Span, list[str]]]


def _style_confidence(style: StyleEvidence) -> str:
    if style.words < _MIN_WORDS:
        return "low"
    if style.agreeing >= 5 and style.spread >= 0.6 and style.words >= 4000:
        return "high"
    if style.agreeing >= 3 and style.words >= 3000:
        return "medium"
    return "low"


def ai_writing(meta: PaperMetadata) -> AiWriting:
    prose = _prose(meta)
    style = style_evidence(prose)
    disclosures = _disclosures(meta)
    used = [d for d in disclosures if not d.denies]
    scopes = tuple(sorted({s for d in used for s in d.scopes}))
    vendors = tuple(dict.fromkeys(v for d in used for v in d.vendors))
    style_score = round(5 + (STYLE_CEILING - 5) * style.score)
    families = len(style.signals)
    pattern = (
        f"{style.agreeing} of {families} pattern families at model-typical levels over "
        f"{style.words} words of prose, model-typical in {style.recurring_in} of "
        f"{style.sections} sections (style alone: {style_score}/100)"
    )
    if "text" in scopes:
        score, confidence = max(90, style_score), "high"
        lead = f"the authors state AI assisted the text ({', '.join(scopes)})"
    else:
        score, confidence = style_score, _style_confidence(style)
        if used:
            lead = (
                f"the authors state AI use for {', '.join(scopes) or 'an unspecified purpose'}, "
                "not for the text; the score rests on recurring style patterns"
            )
        elif any(d.denies for d in disclosures):
            lead = "the authors state they did not use AI; the score rests on style patterns"
        else:
            lead = "no AI-use statement found; the score rests on recurring style patterns"
    detail = f"AI-writing likelihood {score}/100 ({confidence} confidence): {lead}; {pattern}"
    warn = "text" in scopes or score >= 55
    return AiWriting(
        score=score, confidence=confidence, detail=detail, warn=warn, disclosed=bool(used),
        scopes=scopes, vendors=vendors, disclosures=disclosures, style=style,
        style_score=style_score,
        style_spans=_style_spans(prose) if style_score >= 40 else [],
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
