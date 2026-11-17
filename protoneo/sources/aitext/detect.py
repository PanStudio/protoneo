"""Measure style patterns common in model output, and find AI-use statements, as a hint
for the reader.

Runs on any source when it is parsed, or on pasted text, before and apart from any run. The
two findings stay apart. An AI-use statement is reported as declared assistance, with the
vendors the writers name; it never moves the style-pattern signal, because a declared
editing aid says nothing about the research. The signal rests on recurrence: a person
reaches for a semicolon, a "rather than" or an active sentence some of the time; a model
does it in every section. Each pattern family (stock vocabulary and phrases, signposts,
semicolon and colon elaboration, "not X but Y" contrast, participial tails, a low
passive-voice share, uniform sentence length) is measured as a rate over the whole text and placed
between a human and a model reference level; the weighted result is discounted when the
patterns sit in a few sections only.

Style is circumstantial: careful writers edit model output, and plain or non-native prose
can look formulaic. So the signal is not a calibrated probability of authorship, stays at or
below ``STYLE_CEILING``, and is high-confidence only when most families agree across most
sections of a long text. The reference levels come from computer-systems research articles.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from protoneo.core.aitext import (
    AiTextBand,
    AiTextConfidence,
    AiTextPassage,
    AiTextReport,
    AiTextSection,
    AiTextSignal,
    AiUseDisclosure,
    AiUseStatement,
)
from protoneo.core.spec import Locator, Span
from protoneo.sources.anatomy import extract_metadata, unspace_numbers

__all__ = ["STYLE_CEILING", "VERSION", "analyze", "analyze_text"]

VERSION = "patterns-4"
STYLE_CEILING = 85
"""The highest value the style-pattern signal can reach."""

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
    r"(?:the )?auth\w* (?:have |has )?(?:reviewed|verified|checked|edited|take|takes|hold|"
    r"holds|are|is|remain)[^.;]*",
    re.I,
)
_SCOPES = (
    ("text", re.compile(
        r"writ|draft|edit|polish|proofread|\btext\b|prose|manus\w*|grammar|language|"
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
    """One family of AI-typical patterns, measured over the whole text."""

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


def _in_disclosure(span: Span) -> bool:
    return any(_DISCLOSURE_SECTION.search(p) for p in span.locator.section_path)


def _prose(body: Sequence[Span], skip: Collection[str]) -> list[Span]:
    return [
        s for s in body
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
    words, signals = _signals(unspace_numbers(" ".join(s.text for s in spans)))
    by_section: dict[str, list[str]] = {}
    for span in spans:
        by_section.setdefault(_section(span), []).append(unspace_numbers(span.text))
    measured = recurring = 0
    for texts in by_section.values():
        text = " ".join(texts)
        if len(text.split()) < _SECTION_WORDS:
            continue
        measured += 1
        _, local = _signals(text)
        # Section-level rates are noisy, so a section counts at a lower bar than the whole text.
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


def _disclosures(body: Sequence[Span]) -> list[Disclosure]:
    out = []
    for span in body:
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
                # study of LLMs that "used GPT-4 to predict" is not a disclosure.
                if not re.search(r"\bAI[- ]assist|\bgenerative AI\b", sentence, re.I):
                    continue
            core = _ACCOUNTABILITY.sub("", sentence)
            scopes = tuple(name for name, p in _SCOPES if p.search(core))
            at = re.search(re.escape(tool.group(0)), span.text)
            vendors = tuple(v for v, p in _VENDORS if p.search(sentence))
            out.append(Disclosure(span, at or tool, scopes, denies, vendors))
    # A document that marks each section "AI assistance [1]" repeats one statement; the
    # scoped statements say what it covers, so the bare markers add nothing beside them.
    if any(d.scopes for d in out):
        out = [d for d in out if d.scopes or d.denies]
    return out[:1] + [d for d in out[1:] if d.scopes or d.denies] if out else out


_PASSAGE_MIN_WORDS = 20
_PASSAGES = 40
_LIMITS = [
    "Pattern evidence, not proof: edited model output can read as human, and plain or "
    "non-native prose can read as formulaic.",
    "The reference levels come from computer-systems research articles; other fields "
    "write differently.",
    "The number is a style-pattern signal. It is not a calibrated probability that AI "
    "wrote the text and not a share of AI-written words.",
    "Declared editing or language assistance is not evidence about the research.",
    "A hint for the reader. No score, panel prompt or record reads it.",
]


def _marker_patterns() -> list[re.Pattern[str]]:
    return [p for name, _, p, *_ in _FAMILIES if name != "elaboration"]


def _passages(prose: Sequence[Span]) -> list[AiTextPassage]:
    """The prose spans densest in AI-typical patterns, with the patterns each contains."""
    patterns = _marker_patterns()
    found = []
    for span in prose:
        text = unspace_numbers(span.text)
        words = len(text.split())
        hits = [m.group(0).strip(" ,") for p in patterns for m in p.finditer(text)]
        if words >= _PASSAGE_MIN_WORDS and len(hits) >= 2:
            density = round(100 * len(hits) / words, 1)
            markers = list(dict.fromkeys(h.lower() for h in hits))
            found.append(AiTextPassage(span_id=span.span_id, page=span.locator.page,
                                       density=density, markers=markers))  # fmt: skip
    found.sort(key=lambda p: -p.density)
    return found[:_PASSAGES]


def _likelihood(strength: float) -> int:
    return round(5 + (STYLE_CEILING - 5) * strength)


def _sections(prose: Sequence[Span]) -> list[AiTextSection]:
    groups: dict[str, list[Span]] = {}
    for span in prose:
        groups.setdefault(_section(span), []).append(span)
    out = []
    for title, spans in groups.items():
        text = unspace_numbers(" ".join(s.text for s in spans))
        words = len(text.split())
        likelihood = None
        if words >= _SECTION_WORDS:
            _, local = _signals(text)
            likelihood = _likelihood(sum(_WEIGHTS[s.name] * s.strength for s in local))
        first = spans[0]
        out.append(AiTextSection(title=title or "Untitled", span_id=first.span_id,
                                 page=first.locator.page, words=words,
                                 likelihood=likelihood))  # fmt: skip
    return out


def _style_confidence(style: StyleEvidence) -> AiTextConfidence:
    if style.words < _MIN_WORDS:
        return "low"
    if style.agreeing >= 5 and style.spread >= 0.6 and style.words >= 4000:
        return "high"
    if style.agreeing >= 3 and style.words >= 3000:
        return "medium"
    return "low"


_SCOPE_WORDS = {"text": "the text", "code": "code", "method": "the method"}


def _band(likelihood: int) -> AiTextBand:
    return "ai_typical" if likelihood >= 55 else "mixed" if likelihood >= 35 else "human_typical"


def _quote(d: Disclosure) -> str:
    for sentence in _SENTENCE.split(d.span.text):
        if d.match.group(0) in sentence:
            return sentence.strip()
    return d.span.text.strip()


def analyze(
    spans: Sequence[Span], source_id: str | None = None, *, front_matter: bool = True
) -> AiTextReport:
    """The hint for a parsed source. ``front_matter`` skips the title and byline,
    which a document has and pasted text does not."""
    meta = extract_metadata(list(spans))
    skip = {s.span_id for s in meta.front_matter} if front_matter else set()
    prose = _prose(meta.body, skip)
    style = style_evidence(prose)
    disclosures = _disclosures(meta.body)
    used = [d for d in disclosures if not d.denies]
    scopes = sorted({s for d in used for s in d.scopes})
    vendors = list(dict.fromkeys(v for d in used for v in d.vendors))
    likelihood = _likelihood(style.score)
    if used:
        what = ", ".join(_SCOPE_WORDS[x] for x in scopes) or "an unspecified purpose"
        named = ", ".join(vendors) or "tool unnamed"
        lead = (
            f"The writers declare AI assistance with {what} ({named}). The style-pattern "
            "signal is measured apart from that statement."
        )
    elif any(d.denies for d in disclosures):
        lead = "The writers state they did not use AI."
    else:
        lead = "No AI-use statement found."
    summary = (
        f"{lead} Style-pattern signal: {style.agreeing} of {len(style.signals)} pattern "
        "families sit at "
        f"model-typical levels over {style.words:,} words of prose, and the patterns are "
        f"model-typical in {style.recurring_in} of {style.sections} sections."
    )
    limits = list(_LIMITS)
    if style.words < _MIN_WORDS:
        limits.insert(0, f"Under {_MIN_WORDS:,} words of prose: the style rates are noise.")
    return AiTextReport(
        version=VERSION, source_id=source_id, likelihood=likelihood,
        confidence=_style_confidence(style), band=_band(likelihood), basis="style",
        summary=summary, words=style.words, style_likelihood=likelihood,
        style_ceiling=STYLE_CEILING,
        disclosure=AiUseDisclosure(
            disclosed=bool(used), denied=any(d.denies for d in disclosures) and not used,
            scopes=scopes, vendors=vendors,  # type: ignore[arg-type]
            statements=[
                AiUseStatement(span_id=d.span.span_id, quote=_quote(d), page=d.span.locator.page,
                               scopes=list(d.scopes), vendors=list(d.vendors),  # type: ignore[arg-type]
                               denies=d.denies)
                for d in disclosures
            ],
        ),
        signals=[
            AiTextSignal(name=s.name, label=s.label, value=s.value, unit=s.unit,
                         strength=round(s.strength, 2), examples=list(s.examples))
            for s in style.signals
        ],
        sections_measured=style.sections, sections_recurring=style.recurring_in,
        sections=_sections(prose), passages=_passages(prose), limits=limits,
    )  # fmt: skip


_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")


def analyze_text(text: str) -> AiTextReport:
    """The estimate for plain or Markdown text: blank lines separate paragraphs and
    ``#`` headings start sections."""
    spans: list[Span] = []
    path = ["Text"]
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        block = block.strip()
        if not block:
            continue
        heading = _MD_HEADING.match(block) if "\n" not in block else None
        if heading:
            path = ["Text", heading.group(2).strip()]
        seq = len(spans)
        spans.append(Span(source_id="text", span_id=f"text:{seq:05d}", seq=seq,
                          kind="heading" if heading else "paragraph",
                          locator=Locator(section_path=list(path)), text=block))  # fmt: skip
    return analyze(spans, front_matter=False)
