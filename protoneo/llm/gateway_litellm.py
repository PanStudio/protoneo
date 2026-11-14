"""The LiteLLM adapter for the gateway contract (architecture section 13).

``LiteLLMGateway`` talks to one OpenAI-compatible endpoint, normally a LiteLLM
proxy whose model names are ``node/model`` routes. It calls
``litellm.acompletion`` directly instead of going through the legacy
``LLMClient`` so that it needs no settings file. It keeps the legacy client's
behaviors: retries on transient errors, served-model integrity (rule 11),
thinking-tag stripping and the ``reasoning_effort`` control LM Studio honors.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Mapping
from typing import Any

import litellm
from litellm import exceptions as llm_errors

from protoneo.core.spec import InferenceParams
from protoneo.llm import gateway_discovery
from protoneo.llm.errors import sanitize_error_message
from protoneo.llm.gateway import TokenCallback
from protoneo.llm.model_identity import model_family, served_model_matches
from protoneo.llm.structured import strip_thinking_output
from protoneo.llm.types import (
    ChatMessage,
    LLMRequest,
    LLMResult,
    ModelInfo,
    ModelTier,
    TokenUsage,
    ToolCall,
)

__all__ = ["LiteLLMGateway", "ServedModelMismatch", "thinking_controls"]

logger = logging.getLogger("protoneo.llm.gateway_litellm")

DEFAULT_TIMEOUT_S = 600.0
DEFAULT_ATTEMPTS = 3
DEFAULT_RETRY_DELAY_S = 2.0
_THINKING_OFF = frozenset({"", "none", "off"})
_RETRYABLE = (
    llm_errors.RateLimitError,
    llm_errors.ServiceUnavailableError,
    llm_errors.Timeout,
    llm_errors.APIConnectionError,
    llm_errors.InternalServerError,
    llm_errors.BadGatewayError,
    ConnectionError,
    TimeoutError,
)


class ServedModelMismatch(ValueError):
    """The endpoint answered with a model other than the one requested (rule 11)."""


def thinking_controls(inference: InferenceParams) -> dict[str, Any]:
    """Return the request ``extra_body`` with the thinking controls applied (D-23).

    ``reasoning_effort`` None or ``"none"`` turns thinking off and sends both
    controls, because LM Studio honors only the first and llama.cpp and
    Lemonade honor only the second. Any other value turns thinking on.
    """
    extra = dict(inference.extra_body)
    effort = (inference.reasoning_effort or "").strip().lower()
    enabled = effort not in _THINKING_OFF
    template_kwargs = dict(extra.get("chat_template_kwargs") or {})
    template_kwargs["enable_thinking"] = enabled
    extra["chat_template_kwargs"] = template_kwargs
    extra["reasoning_effort"] = effort if enabled else "none"
    return extra


def _wire_content(message: ChatMessage) -> str | list[dict[str, Any]]:
    if not message.images:
        return message.content
    images = [{"type": "image_url", "image_url": {"url": url}} for url in message.images]
    return [{"type": "text", "text": message.content}, *images]


def _wire_message(message: ChatMessage) -> dict[str, Any]:
    wire: dict[str, Any] = {"role": message.role, "content": _wire_content(message)}
    if message.tool_calls:
        wire["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.name, "arguments": json.dumps(call.arguments)},
            }
            for call in message.tool_calls
        ]
    if message.tool_call_id is not None:
        wire["tool_call_id"] = message.tool_call_id
    return wire


def _parse_arguments(text: str | None) -> dict[str, Any]:
    """Decode tool-call arguments. Invalid JSON is kept raw for the tool loop to report."""
    if not text or not text.strip():
        return {}
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return {"__raw__": text}
    return value if isinstance(value, dict) else {"__raw__": text}


def _tool_calls(message: Any) -> list[ToolCall]:
    calls: list[ToolCall] = []
    for index, raw in enumerate(getattr(message, "tool_calls", None) or []):
        function = getattr(raw, "function", None)
        name = getattr(function, "name", None) or ""
        arguments = getattr(function, "arguments", None)
        calls.append(
            ToolCall(
                id=getattr(raw, "id", None) or f"call_{index}",
                name=name,
                arguments=_parse_arguments(arguments),
            )
        )
    return calls


def _usage(obj: Any) -> TokenUsage:
    usage = getattr(obj, "usage", None)
    if not usage:
        return TokenUsage()
    prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion = int(getattr(usage, "completion_tokens", 0) or 0)
    details = getattr(usage, "completion_tokens_details", None)
    reasoning = int(getattr(details, "reasoning_tokens", 0) or 0) if details else 0
    return TokenUsage(
        prompt_tokens=prompt,
        completion_tokens=completion,
        reasoning_tokens=reasoning,
        total_tokens=prompt + completion,
    )


def _is_retryable(exc: Exception) -> bool:
    if isinstance(exc, _RETRYABLE):
        return True
    status = getattr(exc, "status_code", None)
    return isinstance(status, int) and status >= 500


class _StreamState:
    """Accumulates a streamed completion: content, tool-call deltas by index, usage."""

    def __init__(self) -> None:
        self.content: list[str] = []
        self.tools: dict[int, dict[str, str]] = {}
        self.finish_reason = "stop"
        self.usage = TokenUsage()

    def add(self, chunk: Any, on_token: TokenCallback) -> None:
        if getattr(chunk, "usage", None):
            self.usage = _usage(chunk)
        choices = getattr(chunk, "choices", None) or []
        if not choices:
            return
        choice = choices[0]
        if getattr(choice, "finish_reason", None):
            self.finish_reason = str(choice.finish_reason)
        delta = getattr(choice, "delta", None)
        text = getattr(delta, "content", None)
        if text:
            self.content.append(text)
            on_token(text)
        for raw in getattr(delta, "tool_calls", None) or []:
            index = getattr(raw, "index", None)
            slot = self.tools.setdefault(
                index if isinstance(index, int) else len(self.tools),
                {"id": "", "name": "", "arguments": ""},
            )
            slot["id"] = slot["id"] or (getattr(raw, "id", None) or "")
            function = getattr(raw, "function", None)
            slot["name"] = slot["name"] or (getattr(function, "name", None) or "")
            slot["arguments"] += getattr(function, "arguments", None) or ""

    def tool_calls(self) -> list[ToolCall]:
        return [
            ToolCall(
                id=slot["id"] or f"call_{index}",
                name=slot["name"],
                arguments=_parse_arguments(slot["arguments"]),
            )
            for index, slot in sorted(self.tools.items())
        ]


class LiteLLMGateway:
    """An ``LLMGateway`` over one OpenAI-compatible endpoint such as a LiteLLM proxy."""

    def __init__(
        self,
        api_base: str,
        api_key: str | None = None,
        *,
        model_info: Mapping[str, ModelInfo] | None = None,
        family_overrides: Mapping[str, str] | None = None,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        attempts: int = DEFAULT_ATTEMPTS,
        retry_delay_s: float = DEFAULT_RETRY_DELAY_S,
    ) -> None:
        if attempts < 1:
            raise ValueError("attempts must be at least 1")
        self.api_base = api_base.rstrip("/")
        self._api_key = api_key or "none"
        self._explicit: dict[str, ModelInfo] = dict(model_info or {})
        self._models: dict[str, ModelInfo] = dict(self._explicit)
        self._discovered: dict[str, ModelInfo] = {}
        self.served: frozenset[str] = frozenset()
        """Routes the endpoint listed at the last ``discover``, without caller-supplied ones."""
        self._families = dict(family_overrides or {})
        self.timeout_s = timeout_s
        self.attempts = attempts
        self.retry_delay_s = retry_delay_s

    @classmethod
    def for_openai_compatible(
        cls,
        base_url: str,
        api_key: str | None,
        *,
        model_info: Mapping[str, ModelInfo] | None = None,
        **options: Any,
    ) -> LiteLLMGateway:
        return cls(base_url, api_key, model_info=model_info, **options)

    # Capabilities

    async def discover(self) -> dict[str, ModelInfo]:
        """Fill the model table from the endpoint. Caller-supplied fields win."""
        found = await gateway_discovery.fetch_model_info(
            self.api_base, self._api_key, family_overrides=self._families
        )
        self.served = frozenset(found)
        self._discovered = dict(found)
        for model_id in found:
            self._settle(model_id)
        return dict(self._models)

    def declare(self, model_info: Mapping[str, ModelInfo]) -> None:
        """Add or replace caller-supplied infos, as when another lineup becomes active.
        Infos already declared stay, so a run still calling an older route keeps them."""
        self._explicit.update(model_info)
        for model_id in model_info:
            self._settle(model_id)

    def _settle(self, model_id: str) -> None:
        discovered, explicit = self._discovered.get(model_id), self._explicit.get(model_id)
        if discovered is not None and explicit is not None:
            self._models[model_id] = gateway_discovery.overlay(discovered, explicit)
        else:
            self._models[model_id] = explicit or discovered  # type: ignore[assignment]

    def capabilities(self, model: str) -> ModelInfo:
        known = self._models.get(model)
        if known is not None:
            return known
        # Undiscovered models get no capabilities and count as cloud (fail closed).
        return ModelInfo(
            model_id=model,
            provider=model.split("/", 1)[0] if "/" in model else "gateway",
            family=model_family(model, self._families),
            locality="cloud",
            tier=ModelTier.CLOUD_API,
        )

    def record_capabilities(self, model: str, **flags: bool) -> ModelInfo:
        """Record measured support for ``tool_calling``, ``json_schema`` or ``vision``."""
        info = gateway_discovery.with_flags(self.capabilities(model), flags)
        self._models[model] = info
        return info

    # Generation

    def _call_kwargs(self, req: LLMRequest, *, stream: bool) -> dict[str, Any]:
        info = self.capabilities(req.model)
        inference = req.inference
        kwargs: dict[str, Any] = {
            "model": f"openai/{req.model}",
            "api_base": self.api_base,
            "api_key": self._api_key,
            "messages": [_wire_message(m) for m in req.messages],
            "max_tokens": inference.max_tokens,
            "timeout": self.timeout_s,
            "extra_body": thinking_controls(inference),
        }
        if inference.temperature is not None:
            kwargs["temperature"] = inference.temperature
        if inference.top_p is not None:
            kwargs["top_p"] = inference.top_p
        if req.seed is not None:
            kwargs["seed"] = req.seed
        if req.tools:
            kwargs["tools"] = [
                {"type": "function", "function": t.model_dump()} for t in req.tools
            ]
            kwargs["tool_choice"] = req.tool_choice
        if req.response_format is not None and info.json_schema:
            fmt = req.response_format
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": fmt.name, "schema": fmt.json_schema, "strict": fmt.strict},
            }
        if stream:
            kwargs["stream"] = True
            kwargs["stream_options"] = {"include_usage": True}
        return kwargs

    async def _acompletion(self, kwargs: dict[str, Any]) -> Any:
        for attempt in range(1, self.attempts + 1):
            try:
                return await litellm.acompletion(**kwargs)
            except Exception as exc:
                if not _is_retryable(exc):
                    raise
                if attempt == self.attempts:
                    raise ConnectionError(
                        f"{kwargs['model']} at {self.api_base} failed after "
                        f"{attempt} attempts: {sanitize_error_message(exc)}"
                    ) from exc
                delay = self.retry_delay_s * (2 ** (attempt - 1))
                logger.warning(
                    "LLM attempt %d/%d for %s failed: %s. Retrying in %.1fs",
                    attempt, self.attempts, kwargs["model"],
                    sanitize_error_message(exc), delay,
                )
                await asyncio.sleep(delay)
        raise AssertionError("unreachable")

    def _check_served(self, requested: str, served: object) -> None:
        if not served_model_matches(requested, served):
            raise ServedModelMismatch(
                f"{self.api_base} served model '{served}' instead of the requested "
                f"'{requested}'. Load the requested model on that endpoint or choose "
                "a model it lists."
            )

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        started = time.monotonic()
        if on_token is None:
            response = await self._acompletion(self._call_kwargs(req, stream=False))
            result = self._from_response(req, response)
        else:
            response = await self._acompletion(self._call_kwargs(req, stream=True))
            result = await self._from_stream(req, response, on_token)
        latency = int((time.monotonic() - started) * 1000)
        return result.model_copy(update={"latency_ms": latency})

    def _from_response(self, req: LLMRequest, response: Any) -> LLMResult:
        served = getattr(response, "model", None)
        self._check_served(req.model, served)
        choice = response.choices[0]
        message = choice.message
        return LLMResult(
            content=strip_thinking_output(getattr(message, "content", None) or ""),
            tool_calls=_tool_calls(message),
            finish_reason=str(getattr(choice, "finish_reason", None) or "stop"),
            usage=_usage(response),
            model_served=served if isinstance(served, str) and served else req.model,
        )

    async def _from_stream(
        self, req: LLMRequest, response: Any, on_token: TokenCallback
    ) -> LLMResult:
        served: list[str] = []
        raw = getattr(response, "completion_stream", None)
        if raw is not None and hasattr(raw, "__aiter__"):
            # LiteLLM rewrites chunk.model to the requested name, so read the
            # provider's own chunks to detect a substituted model.
            response.completion_stream = _observe_models(raw, served)
        state = _StreamState()
        checked = False
        try:
            async for chunk in response:
                if not served and getattr(chunk, "model", None):
                    served.append(str(chunk.model))
                if served and not checked:
                    self._check_served(req.model, served[0])
                    checked = True
                state.add(chunk, on_token)
        finally:
            close = getattr(response, "aclose", None)
            if close is not None:
                result = close()
                if asyncio.iscoroutine(result):
                    await result
        return LLMResult(
            content=strip_thinking_output("".join(state.content)),
            tool_calls=state.tool_calls(),
            finish_reason=state.finish_reason,
            usage=state.usage,
            model_served=served[0] if served else req.model,
        )


async def _observe_models(raw: AsyncIterator[Any], served: list[str]) -> AsyncIterator[Any]:
    async for chunk in raw:
        if not served and getattr(chunk, "model", None):
            served.append(str(chunk.model))
        yield chunk
