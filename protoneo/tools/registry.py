"""The tool registry: which tools a participant may call in a given run (§8.3, I-11).

A registry instance is built once and passed through the kernel context. It
holds one tool per canonical name and resolves both canonical (``source.read``)
and wire (``source_read``) names. ``available`` applies three filters in
order: the participant's allow-list, the tool's own availability check, and
confidentiality, which removes every network tool from a confidential run.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from protoneo.core.errors import Conflict, NotFound
from protoneo.tools.base import Tool, ToolContext
from protoneo.tools.ledger_tools import LedgerQueryTool
from protoneo.tools.source_tools import SourceReadTool, SourceSearchTool

__all__ = ["ToolFactory", "ToolRegistry", "default_tool_registry"]

ToolFactory = Callable[[], Tool]


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}
        self._wire: dict[str, str] = {}

    def register(self, factory: ToolFactory) -> Tool:
        """Build the tool and add it. A duplicate canonical or wire name is a ``Conflict``."""
        tool = factory()
        name = tool.spec.name
        wire = tool.spec.wire_name
        if name in self._tools or wire in self._wire:
            raise Conflict(f"tool {name!r} is already registered")
        self._tools[name] = tool
        self._wire[wire] = name
        return tool

    @property
    def names(self) -> list[str]:
        return sorted(self._tools)

    def get(self, name: str) -> Tool:
        """The tool for a canonical or wire name."""
        canonical = name if name in self._tools else self._wire.get(name)
        if canonical is None:
            raise NotFound(f"no tool named {name!r}")
        return self._tools[canonical]

    def available(self, ctx: ToolContext, allow: Sequence[str]) -> list[Tool]:
        """Allowed tools usable in ``ctx``, in allow-list order. Unknown names are skipped."""
        out: list[Tool] = []
        seen: set[str] = set()
        for requested in allow:
            canonical = requested if requested in self._tools else self._wire.get(requested)
            if canonical is None or canonical in seen:
                continue
            seen.add(canonical)
            tool = self._tools[canonical]
            if tool.spec.network and ctx.confidential:
                continue
            if tool.available(ctx):
                out.append(tool)
        return out


def default_tool_registry() -> ToolRegistry:
    """A registry holding source.search, source.read and ledger.query."""
    registry = ToolRegistry()
    for factory in (SourceSearchTool, SourceReadTool, LedgerQueryTool):
        registry.register(factory)
    return registry
