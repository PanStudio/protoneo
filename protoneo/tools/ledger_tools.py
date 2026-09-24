"""``ledger.query``: filtered ledger state through the caller's view (§6.5, §8.3).

The tool reads only ``ToolContext.view``, so a blind viewer sees its own
events and an anonymized viewer sees labels, never participant IDs. Without
a view the tool is unavailable.
"""

from __future__ import annotations

from typing import Any, get_args

from protoneo.ledger.query import query
from protoneo.ledger.types import EventKind
from protoneo.tools.base import BuiltinTool, ToolContext, ToolResult, ToolSpec

__all__ = ["DEFAULT_LIMIT", "LedgerQueryTool"]

DEFAULT_LIMIT = 30
_MAX_LIMIT = 100


class LedgerQueryTool(BuiltinTool):
    spec = ToolSpec(
        name="ledger.query",
        description=(
            "Query the deliberation ledger you can see. Filters combine with AND. "
            "Returns one line per event: id | speaker | kind | verification | status | text."
        ),
        parameters={
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": list(get_args(EventKind))},
                "speaker": {
                    "type": "string",
                    "description": "A speaker label such as 'Panelist A', 'You' or 'system'.",
                },
                "criterion_id": {"type": "string"},
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Keep events with at least one of these tags.",
                },
                "valid": {"type": "boolean", "description": "Only valid (or invalid) events."},
                "open": {
                    "type": "boolean",
                    "description": "Only open (or not open) challenges, questions and corrections.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": _MAX_LIMIT,
                    "default": DEFAULT_LIMIT,
                    "description": "Maximum events returned, most recent kept.",
                },
            },
            "additionalProperties": False,
        },
    )

    def available(self, ctx: ToolContext) -> bool:
        return ctx.view is not None and super().available(ctx)

    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        view = ctx.view
        if view is None:
            return ToolResult.failure("the ledger is not available in this turn")
        events = query(
            view.state,
            view=view,
            kind=args.get("kind"),
            speaker=args.get("speaker"),
            criterion_id=args.get("criterion_id"),
            tags=args.get("tags"),
            valid=args.get("valid"),
            open=args.get("open"),
            as_of=ctx.as_of_seq,
        )
        if not events:
            return ToolResult(content="No ledger events match.")
        limit: int = args.get("limit", DEFAULT_LIMIT)
        shown = events[-limit:]
        criteria = {c.criterion_id: c for c in ctx.criteria}
        lines = [view.render_event(ev, criteria) for ev in shown]
        if len(events) > len(shown):
            lines.insert(
                0,
                f"{len(events)} events match; showing the latest {len(shown)}. "
                "Narrow the filters to see earlier ones.",
            )
        return ToolResult(
            content="\n".join(lines),
            data={"matched": len(events), "shown": len(shown)},
            events=[ev.event_id for ev in shown],
        )
