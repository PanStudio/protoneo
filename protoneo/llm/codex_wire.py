"""Wire format of the ChatGPT Codex backend (an OpenAI Responses API dialect).

``request_body`` turns an ``LLMRequest`` into a Responses request: the first
system message becomes ``instructions`` (the backend requires it), later
system messages become ``developer`` items, assistant tool calls become
``function_call`` items and tool results ``function_call_output`` items.
Tools use native function definitions (rule 12) and ``response_format``
becomes ``text.format`` (rule 13).

``StreamState`` folds the server-sent events into content, tool calls, usage
and the served model name. The backend accepts no ``max_output_tokens``,
``temperature`` or ``seed``; only ``reasoning_effort`` maps to a request field.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from protoneo.llm.gateway import TokenCallback
from protoneo.llm.types import ChatMessage, JsonSchemaFormat, LLMRequest, TokenUsage, ToolCall

__all__ = ["CodexStreamError", "StreamState", "map_effort", "request_body", "strict_compatible"]

DEFAULT_INSTRUCTIONS = "You are a helpful assistant."
EFFORT_ORDER = ("minimal", "low", "medium", "high", "xhigh")
_OFF = frozenset({"", "none", "off"})


class CodexStreamError(RuntimeError):
    """The backend reported a failed or incomplete response."""


def map_effort(requested: str | None, supported: Sequence[str]) -> str | None:
    """The reasoning effort to send, clamped to what the model supports.

    ``None`` leaves the model default. Thinking off (``none``) maps to the
    lowest supported effort, because these models always reason.
    """
    if requested is None:
        return None
    want = requested.strip().lower()
    ranked = [e for e in EFFORT_ORDER if e in supported] or ["low", "medium", "high"]
    if want in _OFF:
        return ranked[0]
    if want in ranked:
        return want
    level = EFFORT_ORDER.index(want) if want in EFFORT_ORDER else EFFORT_ORDER.index("medium")
    below = [e for e in ranked if EFFORT_ORDER.index(e) <= level]
    return below[-1] if below else ranked[0]


def strict_compatible(schema: Any) -> bool:
    """True if every object closes its properties and requires all of them (strict mode)."""
    if isinstance(schema, list):
        return all(strict_compatible(s) for s in schema)
    if not isinstance(schema, dict):
        return True
    if schema.get("type") == "object" or "properties" in schema:
        props = schema.get("properties") or {}
        if schema.get("additionalProperties") is not False:
            return False
        if set(schema.get("required") or []) != set(props):
            return False
    return all(strict_compatible(v) for k, v in schema.items() if k not in ("required", "enum"))


def _message_items(message: ChatMessage) -> list[dict[str, Any]]:
    if message.role == "tool":
        return [
            {"type": "function_call_output", "call_id": message.tool_call_id or "",
             "output": message.content}
        ]  # fmt: skip
    if message.role == "system":
        return [{"role": "developer", "content": message.content}]
    if message.role == "user":
        images = [{"type": "input_image", "image_url": url} for url in message.images]
        text = {"type": "input_text", "text": message.content}
        return [{"role": "user", "content": [text, *images]}]
    items: list[dict[str, Any]] = []
    if message.content:
        items.append({
            "type": "message", "role": "assistant",
            "content": [{"type": "output_text", "text": message.content}],
        })  # fmt: skip
    items += [
        {"type": "function_call", "call_id": call.id, "name": call.name,
         "arguments": json.dumps(call.arguments)}
        for call in message.tool_calls
    ]  # fmt: skip
    return items


def _text_format(fmt: JsonSchemaFormat) -> dict[str, Any]:
    strict = fmt.strict and strict_compatible(fmt.json_schema)
    return {"type": "json_schema", "name": fmt.name, "schema": fmt.json_schema, "strict": strict}


def request_body(req: LLMRequest, model: str, effort: str | None) -> dict[str, Any]:
    messages = list(req.messages)
    instructions = DEFAULT_INSTRUCTIONS
    if messages and messages[0].role == "system":
        instructions = messages.pop(0).content or DEFAULT_INSTRUCTIONS
    body: dict[str, Any] = {
        "model": model, "instructions": instructions, "store": False, "stream": True,
        "input": [item for m in messages for item in _message_items(m)],
    }  # fmt: skip
    if req.tools:
        body["tools"] = [
            {"type": "function", "name": t.name, "description": t.description,
             "parameters": t.parameters or {"type": "object", "properties": {}}, "strict": False}
            for t in req.tools
        ]  # fmt: skip
        body["tool_choice"] = req.tool_choice
        body["parallel_tool_calls"] = True
    if req.response_format is not None:
        body["text"] = {"format": _text_format(req.response_format)}
    if effort is not None:
        body["reasoning"] = {"effort": effort}
    return body


def _arguments(text: str) -> dict[str, Any]:
    """Tool-call arguments. Invalid JSON is kept raw for the tool loop to report."""
    if not text.strip():
        return {}
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return {"__raw__": text}
    return value if isinstance(value, dict) else {"__raw__": text}


class StreamState:
    """Accumulates one streamed response."""

    def __init__(self, on_token: TokenCallback | None = None) -> None:
        self.on_token = on_token
        self.deltas: list[str] = []
        self.messages: list[str] = []
        self.calls: list[ToolCall] = []
        self.usage = TokenUsage()
        self.model: str | None = None
        self.status = "pending"
        self.incomplete_reason: str | None = None

    @property
    def content(self) -> str:
        return "".join(self.messages) if self.messages else "".join(self.deltas)

    @property
    def finish_reason(self) -> str:
        if self.calls:
            return "tool_calls"
        return "length" if self.incomplete_reason == "max_output_tokens" else "stop"

    def feed_line(self, line: str) -> None:
        if not line.startswith("data:"):
            return
        payload = line[5:].strip()
        if not payload or payload == "[DONE]":
            return
        try:
            event = json.loads(payload)
        except json.JSONDecodeError:
            return
        if isinstance(event, dict):
            self.feed(event)

    def feed(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "response.output_text.delta":
            delta = str(event.get("delta") or "")
            self.deltas.append(delta)
            if self.on_token is not None and delta:
                self.on_token(delta)
        elif kind == "response.output_item.done":
            self._item(event.get("item") or {})
        elif kind in ("response.created", "response.in_progress"):
            self._model(event.get("response") or {})
        elif kind in ("response.completed", "response.done", "response.incomplete"):
            self._finish(event.get("response") or {})
        elif kind in ("error", "response.failed"):
            raise CodexStreamError(_error_text(event))

    def _item(self, item: dict[str, Any]) -> None:
        if item.get("type") == "function_call":
            self.calls.append(ToolCall(
                id=str(item.get("call_id") or item.get("id") or f"call_{len(self.calls)}"),
                name=str(item.get("name") or ""),
                arguments=_arguments(str(item.get("arguments") or "")),
            ))  # fmt: skip
        elif item.get("type") == "message":
            parts = item.get("content") or []
            text = "".join(
                str(p.get("text") or p.get("refusal") or "") for p in parts if isinstance(p, dict)
            )
            self.messages.append(text)

    def _model(self, response: dict[str, Any]) -> None:
        if isinstance(response.get("model"), str) and response["model"]:
            self.model = response["model"]

    def _finish(self, response: dict[str, Any]) -> None:
        self._model(response)
        self.status = str(response.get("status") or "completed")
        details = response.get("incomplete_details") or {}
        self.incomplete_reason = details.get("reason") if isinstance(details, dict) else None
        if self.status == "incomplete" and self.incomplete_reason != "max_output_tokens":
            raise CodexStreamError(f"response incomplete: {self.incomplete_reason or 'unknown'}")
        usage = response.get("usage") or {}
        if isinstance(usage, dict):
            details_out = usage.get("output_tokens_details") or {}
            prompt = int(usage.get("input_tokens") or 0)
            completion = int(usage.get("output_tokens") or 0)
            self.usage = TokenUsage(
                prompt_tokens=prompt, completion_tokens=completion,
                reasoning_tokens=int(details_out.get("reasoning_tokens") or 0),
                total_tokens=int(usage.get("total_tokens") or prompt + completion),
            )  # fmt: skip


def _error_text(event: dict[str, Any]) -> str:
    response = event.get("response") if isinstance(event.get("response"), dict) else {}
    error = event.get("error") or (response or {}).get("error") or {}
    if isinstance(error, dict):
        code, message = error.get("code"), error.get("message")
    else:
        code, message = None, str(error)
    code = code or event.get("code")
    message = message or event.get("message") or "no detail"
    return f"Codex backend error {code or ''}: {message}".replace("  ", " ")
