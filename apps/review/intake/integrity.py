"""Consistency at intake: numbers the paper states differently in different places.

``consistency`` finds a count that drifts beyond its own rounding (375k jobs here, 395k
jobs there), an abstract number that never appears in the rest of the paper, and a tool
named at two versions (OpenMPI v1.10 for one experiment, OpenMPI 3.0 for another). Each
is a lead for the panel to confirm against the source, never a verdict.

Whether a model wrote the prose is not a review question here: the AI-text estimate runs
on every source when it is parsed (``protoneo.sources.aitext``) and is shown to the human
reader only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from protoneo.sdk import DocumentAnatomy, Span, unspace_numbers

__all__ = ["consistency"]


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
# A name, then a dotted release: "OpenMPI (v1.10)", "Redis 4.0.6". Not a size ("8.3B"), a
# unit ("4.0 GB") or one of a series of readings ("7.71, 7.27").
_VERSION = re.compile(
    r"\b([A-Z][A-Za-z0-9+#-]*[A-Za-z+#])\s?\(?v?(\d+(?:\.\d+){1,2})\)?"
    r"(?![\d.]*[A-Za-z%×])(?!\s*[,;]?\s*\d)"
)
_NOT_TOOLS = frozenset(
    "Section Sections Sec Figure Figures Fig Figs Table Tables Eq Equation Equations "
    "Algorithm Alg Listing Appendix Chapter Theorem Lemma Corollary Proposition Definition "
    "Remark Example Step Line Lines Page Pages Phase Stage Level Tier Round Case Part "
    "Version Release PCIe DDR LPDDR GDDR HBM NVLink USB SATA Gen".split()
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
        text = unspace_numbers(span.text)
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


def _version_drift(spans: list[Span]) -> list[Mismatch]:
    """One tool named at two releases in different places, as when a baseline runs an
    older release than the rest of the paper uses. Two releases in one sentence are a
    comparison the authors chose, not a lead."""
    seen: dict[str, dict[str, tuple[Span, re.Match[str]]]] = {}
    for span in spans:
        if span.kind in _SKIP_COUNT_KINDS:
            continue
        for m in _VERSION.finditer(unspace_numbers(span.text)):
            if m.group(1) not in _NOT_TOOLS:
                seen.setdefault(m.group(1), {}).setdefault(m.group(2), (span, m))
    out = []
    for name, releases in seen.items():
        (first, (span, m)), *rest = releases.items()
        other = next(((v, s, n) for v, (s, n) in rest if s.span_id != span.span_id), None)
        if other is not None:
            note = f"'{name}' named at version {first} and {other[0]}"
            out.append(Mismatch((span, other[1]), (m, other[2]), note))
    return out


def _abstract_orphans(meta: DocumentAnatomy, spans: list[Span]) -> list[tuple[Span, re.Match[str]]]:
    """Numbers with a unit in the abstract that appear nowhere else in the paper."""
    abstract = [s for s in meta.abstract if s.kind != "heading"]
    ids = {s.span_id for s in meta.abstract}
    rest = unspace_numbers(" ".join(s.text for s in spans if s.span_id not in ids)).replace(",", "")
    out = []
    for span in abstract:
        for m in _ABSTRACT_NUMBER.finditer(unspace_numbers(span.text)):
            if not re.search(rf"(?<![\d.]){re.escape(m.group(1))}(?![\d])", rest):
                out.append((span, m))
    return out


@dataclass(frozen=True)
class Consistency:
    drift: list[Mismatch]
    orphans: list[tuple[Span, re.Match[str]]]
    versions: list[Mismatch]

    @property
    def count(self) -> int:
        return len(self.drift) + len(self.orphans) + len(self.versions)


def consistency(meta: DocumentAnatomy) -> Consistency:
    return Consistency(
        _count_drift(meta.body), _abstract_orphans(meta, meta.body), _version_drift(meta.body)
    )
