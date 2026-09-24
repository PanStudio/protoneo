"""Tool contracts for native tool calling inside turns (architecture §8.3).

A tool has a ``ToolSpec`` with a canonical dotted name (``source.search``) and
a JSON Schema for its arguments. Some OpenAI-compatible servers reject dots in
function names, so the name sent to a model is the ``wire_name``
(``source_search``) and the registry maps it back.

A tool never raises into the turn loop. Bad arguments and lookup failures
come back as a ``ToolResult`` with ``error=True`` and a message the model can
act on.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Protocol, runtime_checkable

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field

from protoneo.core.errors import ProtoNeoError
from protoneo.core.spec import Confidentiality, Criterion
from protoneo.ledger.views import LedgerView
from protoneo.llm.types import ToolDef
from protoneo.store import Store

__all__ = [
    "BuiltinTool",
    "Tool",
    "ToolContext",
    "ToolResult",
    "ToolSpec",
    "check_args",
    "wire_name",
]

_NAME = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$"


def wire_name(name: str) -> str:
    """The function name sent to models: dots become underscores."""
    return name.replace(".", "_")


class ToolSpec(BaseModel):
    """What a model sees of a tool, plus whether the tool leaves the machine (I-11)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(pattern=_NAME)
    description: str
    parameters: dict[str, Any]
    network: bool = False

    @property
    def wire_name(self) -> str:
        return wire_name(self.name)

    def to_def(self) -> ToolDef:
        return ToolDef(
            name=self.wire_name, description=self.description, parameters=self.parameters
        )


class ToolResult(BaseModel):
    """A tool's answer. ``spans`` become citable; ``events`` are ledger IDs surfaced."""

    model_config = ConfigDict(extra="forbid")

    content: str
    data: dict[str, Any] = Field(default_factory=dict)
    spans: list[str] = Field(default_factory=list)
    events: list[str] = Field(default_factory=list)
    error: bool = False

    @classmethod
    def failure(cls, message: str) -> ToolResult:
        return cls(content=f"Error: {message}", error=True)


class ToolContext(BaseModel):
    """The runtime facts a tool call may use. Built per turn, never persisted."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    run_id: str
    viewer_id: str
    as_of_seq: int | None = None
    source_ids: list[str] = Field(default_factory=list)
    confidentiality: Confidentiality
    view: LedgerView | None = None
    criteria: list[Criterion] = Field(default_factory=list)
    store: Store

    @property
    def confidential(self) -> bool:
        return self.confidentiality == "confidential"


@runtime_checkable
class Tool(Protocol):
    spec: ToolSpec

    def available(self, ctx: ToolContext) -> bool: ...

    async def call(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult: ...


def check_args(spec: ToolSpec, args: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """Arguments with null values dropped, and the first schema error (``None`` when valid).

    Models often send ``null`` for an optional argument, which means "not given".
    """
    if not isinstance(args, dict):
        return {}, f"arguments for {spec.wire_name} must be a JSON object"
    cleaned = {k: v for k, v in args.items() if v is not None}
    errors = sorted(
        Draft202012Validator(spec.parameters).iter_errors(cleaned), key=lambda e: list(e.path)
    )
    if not errors:
        return cleaned, None
    first = errors[0]
    where = ".".join(str(p) for p in first.path)
    prefix = f"argument {where!r}: " if where else ""
    return cleaned, f"invalid arguments for {spec.wire_name}: {prefix}{first.message}"


class BuiltinTool(ABC):
    """Validates arguments and turns kernel errors into error results around ``run``."""

    spec: ToolSpec

    def available(self, ctx: ToolContext) -> bool:
        return not (self.spec.network and ctx.confidential)

    async def call(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        cleaned, problem = check_args(self.spec, args)
        if problem is not None:
            return ToolResult.failure(problem)
        if not self.available(ctx):
            return ToolResult.failure(f"{self.spec.wire_name} is not available in this run")
        try:
            return await self.run(cleaned, ctx)
        except (ProtoNeoError, ValueError) as exc:
            return ToolResult.failure(str(exc))

    @abstractmethod
    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult: ...
