"""Source modes (§8.4): what of the source a turn's prompt carries, never a silent cut.

``full`` shows every span when the source fits in its share of the context window.
Otherwise ``retrieval`` shows the outline and turns on the ``source.*`` tools, so a model
with native tool calling reads what it needs. A model without tool calling gets ``pack``:
the outline, then tables, figure and equation descriptions and captions (they carry the
results and are rarely matched by words), then the spans that best match the turn (BM25
over the agenda and the criteria), as many as fit. The pack note states how much of the
source the model sees and which sections it does not see, so it makes no claim about
them. When not even the outline fits, the turn fails with ``ContextBudgetExceeded`` and
the numbers (rule 10).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from protoneo.core.errors import ContextBudgetExceeded
from protoneo.core.spec import Span
from protoneo.sources.render import estimate_tokens, group_by_source, render_full, render_pack
from protoneo.sources.segment import EQUATION_DECODED, FIGURE_DESCRIBED

__all__ = [
    "RETRIEVAL_TOOLS",
    "SOURCE_NOTE",
    "SOURCE_SHARE",
    "SourceMode",
    "SourcePlan",
    "choose_source_mode",
    "source_note",
]

SOURCE_SHARE = 0.6
"""The largest share of the context window the source may take (§8.4)."""
RETRIEVAL_TOOLS = ("source.search", "source.read")
SOURCE_NOTE = (
    "Each span starts with a marker such as ⟦s:12⟧. To cite a span, set span_id to the "
    'marker text without brackets (for example "s:12") and quote the span word for word.'
)
_MACHINE_NOTES = (
    (FIGURE_DESCRIBED, "a vision model's description of a figure"),
    (EQUATION_DECODED, "a machine-decoded equation"),
)
_RETRIEVAL_NOTE = (
    "The source is too long to show in full. Its outline follows, with the marker of each "
    "heading. Use source_search to find passages and source_read to read spans, and cite "
    "only spans you have read."
)
_PACK_NOTE = (
    "The source is too long to show in full. Its outline follows, then the spans that best "
    "match this turn. Cite only spans shown here."
)
_PRIORITY_KINDS = frozenset({"table", "figure", "equation", "caption"})
_PRIORITY_SHARE = 0.5
"""The share of the pack budget tables, figures, equations and captions may take first."""
_WORD = re.compile(r"[a-z0-9]+")
_K1, _B = 1.2, 0.75

SourceMode = Literal["full", "retrieval", "pack"]


@dataclass(frozen=True)
class SourcePlan:
    mode: SourceMode
    text: str
    """The SOURCE section body."""
    tools: tuple[str, ...] = ()
    """Tools the turn needs for this mode, on top of the participant's own."""
    spans_shown: int = 0
    spans_total: int = 0
    percent_shown: int = 100
    """Share of the source's body text in the prompt, by characters."""
    sections_omitted: tuple[str, ...] = ()

    def coverage(self) -> dict[str, object]:
        """What the turn transcript records about the source the prompt carried."""
        return {
            "mode": self.mode, "spans_shown": self.spans_shown, "spans_total": self.spans_total,
            "percent_shown": self.percent_shown, "sections_omitted": list(self.sections_omitted),
        }  # fmt: skip


def source_note(spans: Sequence[Span]) -> str:
    """The marker note, and what machine-described spans are when the source has any.

    A figure description or decoded equation reads like source text but is not the
    source's own words, so a participant must know to weigh it below the text it describes."""
    present = [(m, w) for m, w in _MACHINE_NOTES if any(s.text.startswith(m) for s in spans)]
    if not present:
        return SOURCE_NOTE
    marks = " or ".join(m for m, _ in present)
    kinds = " or ".join(w for _, w in present)
    return (
        f"{SOURCE_NOTE} A span that starts with {marks} holds {kinds}, not the "
        "source's own words. It is weaker evidence: a value read from a described figure is "
        "approximate and may be wrong. Where the text, a caption or a table states the same "
        "thing, cite that instead, and say so when a point rests on a description alone."
    )


def choose_source_mode(
    spans: Sequence[Span],
    *,
    query: str,
    context_window: int,
    overhead_tokens: int,
    max_tokens: int,
    tool_calling: bool,
    model_info: object | None = None,
) -> SourcePlan:
    """The plan for one turn. ``overhead_tokens`` is the prompt without its source.

    A ``context_window`` of 0 means the window is unknown, so the source goes in full.
    """
    full = f"{source_note(spans)}\n\n{render_full(spans)}" if spans else "(no source)"
    body = sum(1 for s in spans if s.kind != "heading")
    if context_window <= 0 or not spans:
        return SourcePlan("full", full, spans_shown=body, spans_total=body)
    room = context_window - overhead_tokens - max_tokens
    limit = min(int(SOURCE_SHARE * context_window), room)
    full_tokens = estimate_tokens(full, model_info)
    if full_tokens <= limit:
        return SourcePlan("full", full, spans_shown=body, spans_total=body)
    note = _RETRIEVAL_NOTE if tool_calling else _PACK_NOTE
    headings = render_pack(spans, []).split("\n\nSelected spans:", 1)[0]
    outline = f"{source_note(spans)}\n\n{note}\n\n{headings}"
    outline_tokens = estimate_tokens(outline, model_info)
    if outline_tokens > limit:
        raise ContextBudgetExceeded(
            f"the source needs about {full_tokens} tokens and its outline alone about "
            f"{outline_tokens}, over the {limit} tokens left for it (a {context_window}-token "
            f"window, {overhead_tokens} for the rest of the prompt, {max_tokens} for the answer)"
        )
    if tool_calling:
        return SourcePlan("retrieval", outline, RETRIEVAL_TOOLS, spans_total=body, percent_shown=0)
    # Room for the longest coverage line, the one that names every section.
    worst = _coverage_line(spans, set())[0]
    budget = limit - outline_tokens - estimate_tokens(worst, model_info)
    chosen = _pack(spans, query, max(0, budget), model_info)
    line, plan = _coverage_line(spans, set(chosen))
    text = f"{source_note(spans)}\n\n{note} {line}\n\n{render_pack(spans, chosen)}"
    return SourcePlan("pack", text, **plan)


def _pack(spans: Sequence[Span], query: str, budget: int, model_info: object | None) -> list[str]:
    """Span IDs for the pack: priority kinds first within their share, then by BM25.

    Each group goes best BM25 score first and takes a span only while it fits.
    """
    ranked = sorted(zip(_bm25(spans, query), spans, strict=True), key=lambda t: (-t[0], t[1].seq))
    chosen: list[str] = []
    used = 0

    def take(span: Span, cap: float) -> None:
        nonlocal used
        cost = estimate_tokens(span.text, model_info) + 8
        if used + cost <= cap:
            chosen.append(span.span_id)
            used += cost

    for _, span in ranked:
        if span.kind in _PRIORITY_KINDS:
            take(span, _PRIORITY_SHARE * budget)
    for score, span in ranked:
        if score <= 0:
            break
        if span.span_id not in chosen:
            take(span, budget)
    return chosen


def _sections(spans: Sequence[Span]) -> list[tuple[str, list[Span]]]:
    """Each heading's title with the body spans up to the next heading, per source."""
    out: list[tuple[str, list[Span]]] = []
    for group in group_by_source(spans):
        for span in group:
            if span.kind == "heading":
                out.append((span.text.strip().lstrip("#").strip(), []))
            elif out:
                out[-1][1].append(span)
    return out


def _coverage_line(spans: Sequence[Span], chosen: set[str]) -> tuple[str, dict[str, Any]]:
    """The sentence that tells the model what it sees, and the plan's coverage fields."""
    body = [s for s in spans if s.kind != "heading"]
    shown = [s for s in body if s.span_id in chosen]
    total_chars = sum(len(s.text) for s in body) or 1
    percent = round(100 * sum(len(s.text) for s in shown) / total_chars)
    percent = max(percent, 1) if shown else 0
    omitted = tuple(dict.fromkeys(
        title for title, members in _sections(spans)
        if members and not any(s.span_id in chosen for s in members)
    ))  # fmt: skip
    line = f"You see {len(shown)} of {len(body)} spans (about {percent}% of the source)."
    if omitted:
        line += f" Sections with no span shown: {', '.join(omitted)}."
    line += " Make no claim about what you have not seen."
    fields: dict[str, Any] = {
        "spans_shown": len(shown), "spans_total": len(body), "percent_shown": percent,
        "sections_omitted": omitted,
    }  # fmt: skip
    return line, fields


def _bm25(spans: Sequence[Span], query: str) -> list[float]:
    docs = [_WORD.findall(s.text.lower()) for s in spans]
    terms = set(_WORD.findall(query.lower()))
    n = len(docs)
    avg = sum(len(d) for d in docs) / n if n else 0.0
    df = Counter(t for d in docs for t in set(d) if t in terms)
    scores: list[float] = []
    for d in docs:
        tf = Counter(t for t in d if t in terms)
        s = 0.0
        for t, f in tf.items():
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * f * (_K1 + 1) / (f + _K1 * (1 - _B + _B * len(d) / (avg or 1)))
        scores.append(s)
    return scores
