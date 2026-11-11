"""The native tool loop inside one turn attempt, and the turn transcript (§8.3, rule 12).

Tool calls come only from the model's native ``tool_calls``. Nothing parses
calls out of text.

Structured output and tools do not mix well: some servers ignore tools when
``response_format`` is set, others ignore the format when tools are offered.
So while tools are offered the loop sends no ``response_format``. When the
model stops calling tools and its answer is not already a JSON object that
validates against the turn's schema, or when the per-turn call limit is
reached, the loop makes one final call with the ``response_format``,
``tool_choice="none"`` and no tools. A tool phase answer that already
satisfies the schema skips that extra call; any other JSON object gets the
format-constrained call, since it would only fail the contract check.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from jsonschema import exceptions as schema_errors
from jsonschema import validators

from protoneo.core.canonical import canonical_json, sha256_hex
from protoneo.llm.gateway import LLMGateway, TokenCallback
from protoneo.llm.gateway_litellm import ServedModelMismatch
from protoneo.llm.model_identity import served_model_matches
from protoneo.llm.types import ChatMessage, JsonSchemaFormat, LLMRequest, LLMResult, ToolCall
from protoneo.tools.base import Tool, ToolContext, ToolResult

__all__ = ["ToolLoop", "Transcript"]

_LIMIT_MESSAGE = "The tool call limit for this turn is reached. Answer now without tools."


@dataclass
class Transcript:
    """Every model call, tool call and attempt verdict of one turn, plus summed usage."""

    entries: list[dict[str, Any]] = field(default_factory=list)
    usage: dict[str, Any] = field(
        default_factory=lambda: {
            "prompt_tokens": 0, "completion_tokens": 0, "reasoning_tokens": 0,
            "total_tokens": 0, "cost": 0.0,
        }
    )  # fmt: skip
    latency_ms: int = 0
    model_served: str | None = None
    tool_calls_used: int = 0

    def record_call(self, attempt: int, req: LLMRequest, result: LLMResult) -> None:
        for key in self.usage:
            self.usage[key] += getattr(result.usage, key)
        self.latency_ms += result.latency_ms
        self.model_served = result.model_served
        self.entries.append(
            {
                "type": "llm_call",
                "attempt": attempt,
                "messages_digest": sha256_hex(canonical_json(req.messages)),
                "message_count": len(req.messages),
                "tools": [t.name for t in req.tools],
                "tool_choice": req.tool_choice if req.tools else None,
                "response_format": req.response_format.name if req.response_format else None,
                "seed": req.seed,
                "content": result.content,
                "tool_calls": [c.model_dump() for c in result.tool_calls],
                "finish_reason": result.finish_reason,
                "model_served": result.model_served,
                "usage": result.usage.model_dump(),
                "latency_ms": result.latency_ms,
                "cached": result.cached,
            }
        )

    def record_tool(self, attempt: int, call: ToolCall, result: ToolResult) -> None:
        self.entries.append(
            {
                "type": "tool_call",
                "attempt": attempt,
                "call_id": call.id,
                "name": call.name,
                "arguments": call.arguments,
                "content": result.content,
                "spans": list(result.spans),
                "events": list(result.events),
                "error": result.error,
            }
        )

    def record_source(self, coverage: dict[str, Any]) -> None:
        """The source mode and how much of the source the prompt carried (§8.4)."""
        self.entries.append({"type": "source", **coverage})

    def record_attempt(self, attempt: int, violations: Sequence[str], error: str | None) -> None:
        verdict = "error" if error else ("rejected" if violations else "accepted")
        self.entries.append(
            {
                "type": "attempt",
                "attempt": attempt,
                "verdict": verdict,
                "violations": list(violations),
                "error": error,
            }
        )

    def to_bytes(self) -> bytes:
        return canonical_json(self.entries).encode("utf-8")


def _satisfies_schema(text: str, schema: dict[str, Any]) -> bool:
    """Whether the answer is one JSON object, alone or inside one code fence, that
    validates against ``schema``. Many models fence their JSON when no format is set,
    and calling the model again for an object that already fits doubles the turn."""
    body = text.strip()
    if body.startswith("```") and body.endswith("```") and body.count("```") == 2:
        body = body[3:-3].removeprefix("json").strip()
    try:
        value = json.loads(body)
    except ValueError:
        return False
    if not isinstance(value, dict):
        return False
    try:
        validator = validators.validator_for(schema)(schema)
        return bool(validator.is_valid(value))
    except schema_errors.SchemaError:
        return False


@dataclass(frozen=True)
class ToolLoop:
    """Runs one attempt: tool calls up to the per-turn limit, then the answer."""

    llm: LLMGateway
    tools: Sequence[Tool]
    tool_ctx: ToolContext | None
    max_calls: int
    response_format: JsonSchemaFormat | None
    on_token: TokenCallback | None = None

    async def run(self, base: LLMRequest, attempt: int, transcript: Transcript) -> LLMResult:
        """The final answer for ``base``. Raises ``ServedModelMismatch`` on a wrong model."""
        final = base.model_copy(
            update={"tools": [], "tool_choice": "none", "response_format": self.response_format}
        )
        if not self.tools or self.tool_ctx is None:
            return await self._generate(final, attempt, transcript)
        defs = [t.spec.to_def() for t in self.tools]
        messages = list(base.messages)
        while transcript.tool_calls_used < self.max_calls:
            req = base.model_copy(
                update={"messages": list(messages), "tools": defs, "tool_choice": "auto",
                        "response_format": None}
            )  # fmt: skip
            result = await self._generate(req, attempt, transcript)
            if not result.tool_calls:
                fmt = self.response_format
                if fmt is None or _satisfies_schema(result.content, fmt.json_schema):
                    return result
                break
            messages.append(
                ChatMessage(role="assistant", content=result.content, tool_calls=result.tool_calls)
            )
            for call in result.tool_calls:
                answer = await self._call_tool(call, transcript)
                transcript.record_tool(attempt, call, answer)
                messages.append(
                    ChatMessage(role="tool", content=answer.content, tool_call_id=call.id)
                )
        final = final.model_copy(update={"messages": messages})
        return await self._generate(final, attempt, transcript)

    async def _generate(self, req: LLMRequest, attempt: int, transcript: Transcript) -> LLMResult:
        result = await self.llm.generate(req, on_token=self.on_token)
        transcript.record_call(attempt, req, result)
        if not served_model_matches(req.model, result.model_served):
            raise ServedModelMismatch(
                f"served model {result.model_served!r} instead of the requested {req.model!r}"
            )
        return result

    async def _call_tool(self, call: ToolCall, transcript: Transcript) -> ToolResult:
        if transcript.tool_calls_used >= self.max_calls:
            return ToolResult.failure(_LIMIT_MESSAGE)
        transcript.tool_calls_used += 1
        if "__raw__" in call.arguments:
            return ToolResult.failure(f"the arguments for {call.name} were not valid JSON")
        tool = self._find(call.name)
        if tool is None or self.tool_ctx is None:
            offered = ", ".join(t.spec.wire_name for t in self.tools)
            return ToolResult.failure(f"there is no tool named {call.name!r}; use one of {offered}")
        try:
            return await tool.call(dict(call.arguments), self.tool_ctx)
        except Exception as exc:  # a tool must not end the turn
            return ToolResult.failure(f"{call.name} failed: {exc}")

    def _find(self, name: str) -> Tool | None:
        for tool in self.tools:
            if name in (tool.spec.wire_name, tool.spec.name):
                return tool
        return None
