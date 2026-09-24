"""``source.search`` and ``source.read`` over the run's sources (§8.3, §8.4 retrieval mode).

Both tools mark spans exactly as ``render_full`` does: ``⟦s:<seq>⟧`` for a
single source, ``⟦s<k>:<seq>⟧`` when the run has several, where ``k`` is the
1-based position of the source in ``ToolContext.source_ids``. A model can
cite whatever these tools return with the marker it saw.
"""

from __future__ import annotations

from typing import Any

from protoneo.core.spec import Span
from protoneo.sources.render import span_marker
from protoneo.sources.search import search_spans
from protoneo.sources.segment import row_to_span
from protoneo.sources.verify import SpanLookup
from protoneo.tools.base import BuiltinTool, ToolContext, ToolResult, ToolSpec

__all__ = ["MAX_READ_SPANS", "SNIPPET_CHARS", "SourceReadTool", "SourceSearchTool"]

SNIPPET_CHARS = 600
MAX_READ_SPANS = 30


def _marker(span_source: str, seq: int, ctx: ToolContext) -> str:
    if len(ctx.source_ids) <= 1:
        return span_marker(seq)
    return span_marker(seq, ctx.source_ids.index(span_source) + 1)


def _snippet(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= SNIPPET_CHARS else flat[: SNIPPET_CHARS - 1] + "…"


class SourceSearchTool(BuiltinTool):
    spec = ToolSpec(
        name="source.search",
        description=(
            "Full-text search (BM25) over the spans of the sources under discussion. "
            "Returns the best-matching spans with their markers, trimmed to about "
            f"{SNIPPET_CHARS} characters. Use source_read for the full text."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "description": "Words to search for."},
                "k": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 20,
                    "default": 8,
                    "description": "Number of spans to return.",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    )

    def available(self, ctx: ToolContext) -> bool:
        return bool(ctx.source_ids) and super().available(ctx)

    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        query: str = args["query"]
        hits = await search_spans(ctx.store, ctx.source_ids, query, int(args.get("k", 8)))
        if not hits:
            return ToolResult(content=f"No spans match {query!r}.")
        lines = [f"{len(hits)} spans match {query!r}, best first:"]
        lines += [f"{_marker(h.source_id, h.seq, ctx)} {_snippet(h.text)}" for h in hits]
        data = {
            "hits": [
                {"span_id": h.span_id, "source_id": h.source_id, "seq": h.seq, "score": h.score}
                for h in hits
            ]
        }
        return ToolResult(content="\n".join(lines), data=data, spans=[h.span_id for h in hits])


class SourceReadTool(BuiltinTool):
    spec = ToolSpec(
        name="source.read",
        description=(
            "Read the full text of source spans, either by reference (a marker such as "
            "'s:12', 's2:12' or a span ID) or by an inclusive seq range. At most "
            f"{MAX_READ_SPANS} spans per call. With several sources, a range needs 'source'."
        ),
        parameters={
            "type": "object",
            "properties": {
                "spans": {
                    "type": "array",
                    "items": {"type": "string", "minLength": 1},
                    "minItems": 1,
                    "maxItems": MAX_READ_SPANS,
                    "description": "Span references to read.",
                },
                "from_seq": {"type": "integer", "minimum": 0, "description": "First seq."},
                "to_seq": {"type": "integer", "minimum": 0, "description": "Last seq."},
                "source": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "1-based source number for a range when there are several.",
                },
            },
            "additionalProperties": False,
        },
    )

    def available(self, ctx: ToolContext) -> bool:
        return bool(ctx.source_ids) and super().available(ctx)

    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        if "spans" in args:
            if "from_seq" in args or "to_seq" in args:
                return ToolResult.failure("give either 'spans' or a seq range, not both")
            return await self._by_ref(args["spans"], ctx)
        if "from_seq" not in args:
            return ToolResult.failure("give 'spans' or 'from_seq' (with optional 'to_seq')")
        return await self._by_range(args, ctx)

    async def _by_ref(self, refs: list[str], ctx: ToolContext) -> ToolResult:
        spans: list[Span] = []
        for source_id in ctx.source_ids:
            spans += [row_to_span(r) for r in await ctx.store.spans.list(source_id)]
        lookup = SpanLookup(spans)
        found: list[Span] = []
        missing: list[str] = []
        for ref in refs:
            span = lookup.resolve(ref)
            if span is None:
                missing.append(ref)
            elif span not in found:
                found.append(span)
        if not found:
            return ToolResult.failure(f"no span matches {missing}")
        note = f"Not found: {', '.join(missing)}" if missing else ""
        return self._result(found, ctx, note)

    async def _by_range(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        index = args.get("source")
        if index is None:
            if len(ctx.source_ids) > 1:
                return ToolResult.failure(
                    f"there are {len(ctx.source_ids)} sources; give 'source' (1-based)"
                )
            index = 1
        if index > len(ctx.source_ids):
            return ToolResult.failure(f"source must be between 1 and {len(ctx.source_ids)}")
        low: int = args["from_seq"]
        high: int = args.get("to_seq", low + MAX_READ_SPANS - 1)
        if high < low:
            return ToolResult.failure("to_seq must not be less than from_seq")
        capped = min(high, low + MAX_READ_SPANS - 1)
        source_id = ctx.source_ids[index - 1]
        rows = await ctx.store.spans.list(source_id, from_seq=low, to_seq=capped)
        if not rows:
            return ToolResult.failure(f"no spans with seq {low}..{capped} in source {index}")
        note = ""
        if capped < high:
            note = (
                f"Stopped at seq {capped} ({MAX_READ_SPANS} spans); "
                f"call again with from_seq={capped + 1}."
            )
        return self._result([row_to_span(r) for r in rows], ctx, note)

    @staticmethod
    def _result(spans: list[Span], ctx: ToolContext, note: str) -> ToolResult:
        blocks = [f"{_marker(s.source_id, s.seq, ctx)} {s.text}" for s in spans]
        if note:
            blocks.append(note)
        return ToolResult(content="\n\n".join(blocks), spans=[s.span_id for s in spans])
