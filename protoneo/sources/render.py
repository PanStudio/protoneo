"""Prompt renderings of sources with span markers, and the way back from a marker to a span.

``render_full`` prefixes every span with ``⟦s:<seq>⟧`` (architecture §8.4).
When the rendering holds more than one source, markers carry a 1-based source
index, ``⟦s<k>:<seq>⟧``, so they stay unique. Sources are indexed in order of
first appearance in the span list, and ``group_by_source`` is the single
definition of that order for rendering and for resolving citations.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence

from protoneo.core.errors import NotFound
from protoneo.core.spec import OutlineEntry, Span

__all__ = [
    "estimate_tokens",
    "group_by_source",
    "render_full",
    "render_pack",
    "resolve_span_ref",
    "span_marker",
]

_REF_RE = re.compile(r"^(?:s(\d*):|s)?(\d+)$")
_REF_STRIP = "⟦⟧[]() \t\n\"'"
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


def span_marker(seq: int, source_index: int | None = None) -> str:
    """The marker for a span: ``⟦s:12⟧``, or ``⟦s2:12⟧`` for source 2 of several."""
    prefix = "s" if source_index is None else f"s{source_index}"
    return f"⟦{prefix}:{seq}⟧"


def group_by_source(spans: Iterable[Span]) -> list[list[Span]]:
    """Spans grouped per source in order of first appearance, each group sorted by seq."""
    groups: dict[str, list[Span]] = {}
    for span in spans:
        groups.setdefault(span.source_id, []).append(span)
    return [sorted(group, key=lambda s: s.seq) for group in groups.values()]


def _marker_fn(groups: Sequence[Sequence[Span]]) -> Callable[[Span], str]:
    if len(groups) <= 1:
        return lambda span: span_marker(span.seq)
    index = {group[0].source_id: k for k, group in enumerate(groups, start=1)}
    return lambda span: span_marker(span.seq, index[span.source_id])


def render_full(spans: Iterable[Span]) -> str:
    """Every span of every source, each preceded by its marker, separated by blank lines."""
    groups = group_by_source(spans)
    marker = _marker_fn(groups)
    blocks: list[str] = []
    for k, group in enumerate(groups, start=1):
        if len(groups) > 1:
            blocks.append(f"=== Source {k}: {group[0].source_id} ===")
        blocks.extend(f"{marker(span)} {span.text}" for span in group)
    return "\n\n".join(blocks)


def _derived_outline(group: Sequence[Span]) -> list[OutlineEntry]:
    outline = []
    for span in group:
        if span.kind != "heading":
            continue
        match = _HEADING_RE.match(span.text.strip())
        title = match.group(2) if match else span.text.strip()
        depth = len(match.group(1)) if match else max(1, len(span.locator.section_path))
        outline.append(OutlineEntry(span_id=span.span_id, title=title, depth=depth))
    return outline


def render_pack(
    spans: Iterable[Span],
    selected_ids: Iterable[str],
    outline: Sequence[OutlineEntry] | None = None,
) -> str:
    """An outline (headings with markers) followed by the selected spans in source order.

    ``outline`` defaults to the spans of kind ``heading``. An unknown selected
    ID raises ``NotFound`` rather than being dropped.
    """
    groups = group_by_source(spans)
    marker = _marker_fn(groups)
    by_id = {span.span_id: span for group in groups for span in group}
    selected = set(selected_ids)
    unknown = sorted(selected - by_id.keys())
    if unknown:
        raise NotFound(f"selected spans not in the source: {unknown}")
    entries = (
        list(outline)
        if outline is not None
        else [entry for group in groups for entry in _derived_outline(group)]
    )
    lines = ["Outline:"]
    for entry in entries:
        span = by_id.get(entry.span_id)
        ref = marker(span) if span is not None else entry.span_id
        lines.append(f"{'  ' * (entry.depth - 1)}{ref} {entry.title}")
    passages = [
        f"{marker(span)} {span.text}"
        for group in groups
        for span in group
        if span.span_id in selected
    ]
    return "\n".join(lines) + "\n\nSelected spans:\n\n" + "\n\n".join(passages)


def resolve_span_ref(
    ref: str,
    spans_by_seq: Sequence[Mapping[int, Span]],
    spans_by_id: Mapping[str, Span],
) -> str | None:
    """The span_id a model's citation refers to, or None when it does not resolve.

    Accepts a full span_id, a marker (``⟦s:12⟧``, ``s:12``, ``s2:12``) or a
    bare seq (``12``). ``spans_by_seq`` holds one seq map per source in
    rendering order. A reference without a source index resolves only when
    there is exactly one source, because it is ambiguous otherwise.
    """
    cleaned = ref.strip(_REF_STRIP)
    if cleaned in spans_by_id:
        return cleaned
    match = _REF_RE.match(cleaned.replace(" ", ""))
    if match is None:
        return None
    index_text, seq = match.group(1), int(match.group(2))
    if index_text:
        k = int(index_text)
        if not 1 <= k <= len(spans_by_seq):
            return None
        source = spans_by_seq[k - 1]
    elif len(spans_by_seq) == 1:
        source = spans_by_seq[0]
    else:
        return None
    span = source.get(seq)
    return span.span_id if span is not None else None


def estimate_tokens(text: str, model_info: object | None = None) -> int:
    """Token count from the gateway tokenizer when ``model_info`` offers one, else ``len/4``.

    A tokenizer is any ``count_tokens(text) -> int`` callable on ``model_info``.
    The sources layer cannot import the LLM layer, so this stays duck-typed.
    """
    counter = getattr(model_info, "count_tokens", None)
    if callable(counter):
        counted = counter(text)
        if isinstance(counted, int) and counted >= 0:
            return counted
    return (len(text) + 3) // 4
