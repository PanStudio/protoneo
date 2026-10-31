"""Source modes (§8.4): what of the source a turn's prompt carries, never a silent cut.

``full`` shows every span when the source fits in its share of the context window.
Otherwise ``retrieval`` shows the outline and turns on the ``source.*`` tools, so a model
with native tool calling reads what it needs. A model without tool calling gets ``pack``:
the outline plus the spans that best match the turn (BM25 over the agenda and the
criteria), as many as fit. When not even the outline fits, the turn fails with
``ContextBudgetExceeded`` and the numbers (rule 10).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from protoneo.core.errors import ContextBudgetExceeded
from protoneo.core.spec import Span
from protoneo.sources.render import estimate_tokens, render_full, render_pack

__all__ = [
    "RETRIEVAL_TOOLS",
    "SOURCE_NOTE",
    "SOURCE_SHARE",
    "SourceMode",
    "SourcePlan",
    "choose_source_mode",
]

SOURCE_SHARE = 0.6
"""The largest share of the context window the source may take (§8.4)."""
RETRIEVAL_TOOLS = ("source.search", "source.read")
SOURCE_NOTE = (
    "Each span starts with a marker such as ⟦s:12⟧. To cite a span, set span_id to the "
    'marker text without brackets (for example "s:12") and quote the span word for word.'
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
    full = f"{SOURCE_NOTE}\n\n{render_full(spans)}" if spans else "(no source)"
    if context_window <= 0 or not spans:
        return SourcePlan("full", full)
    room = context_window - overhead_tokens - max_tokens
    limit = min(int(SOURCE_SHARE * context_window), room)
    full_tokens = estimate_tokens(full, model_info)
    if full_tokens <= limit:
        return SourcePlan("full", full)
    note = _RETRIEVAL_NOTE if tool_calling else _PACK_NOTE
    headings = render_pack(spans, []).split("\n\nSelected spans:", 1)[0]
    outline = f"{SOURCE_NOTE}\n\n{note}\n\n{headings}"
    outline_tokens = estimate_tokens(outline, model_info)
    if outline_tokens > limit:
        raise ContextBudgetExceeded(
            f"the source needs about {full_tokens} tokens and its outline alone about "
            f"{outline_tokens}, over the {limit} tokens left for it (a {context_window}-token "
            f"window, {overhead_tokens} for the rest of the prompt, {max_tokens} for the answer)"
        )
    if tool_calling:
        return SourcePlan("retrieval", outline, RETRIEVAL_TOOLS)
    chosen = _pack(spans, query, limit - outline_tokens, model_info)
    return SourcePlan("pack", f"{SOURCE_NOTE}\n\n{note}\n\n{render_pack(spans, chosen)}")


def _pack(spans: Sequence[Span], query: str, budget: int, model_info: object | None) -> list[str]:
    """Span IDs by BM25 score against ``query``, best first, while they fit ``budget``."""
    ranked = sorted(zip(_bm25(spans, query), spans, strict=True), key=lambda t: (-t[0], t[1].seq))
    chosen: list[str] = []
    used = 0
    for score, span in ranked:
        if score <= 0:
            break
        cost = estimate_tokens(span.text, model_info) + 8
        if used + cost > budget:
            continue
        chosen.append(span.span_id)
        used += cost
    return chosen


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
