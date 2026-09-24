"""Deterministic LLM fakes for tests that must not touch the network (rule 20).

``ScriptedLLM`` answers each request with the first ``Rule`` that matches it.
A rule matches on a subset of the request tags and optional content
predicates, and it answers with content, tool calls or a raised error. Every
request is recorded in ``ScriptedLLM.calls`` for assertions.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Self

from protoneo.core.errors import ProtoNeoError
from protoneo.llm.gateway import TokenCallback
from protoneo.llm.types import (
    LLMRequest,
    LLMResult,
    ModelCapability,
    ModelInfo,
    TokenUsage,
    ToolCall,
)

__all__ = [
    "Reply",
    "Responder",
    "Rule",
    "ScriptedLLM",
    "UnscriptedRequest",
    "default_model_info",
]

Reply = str | dict[str, Any] | LLMResult
"""A ``dict`` is sent as its JSON text. An ``LLMResult`` is returned as given."""

Responder = Callable[[LLMRequest], Reply]


class UnscriptedRequest(ProtoNeoError):
    """No rule matched the request and the ScriptedLLM has no default."""

    type_uri = "urn:protoneo:error:unscripted-request"
    title = "Unscripted LLM request"
    status = 500


@dataclass(frozen=True)
class Rule:
    """One scripted answer.

    Matching: every ``tags`` item must be in the request tags, ``contains`` must
    appear in some message, and ``when`` must return true. ``times`` caps how
    often the rule can match; an exhausted rule is skipped.

    Answer: ``error`` is raised if set. Otherwise the reply is ``content`` (a
    string, a dict sent as JSON, or a callable computing either from the
    request) plus ``tool_calls``. ``chunks`` splits the content across that many
    ``on_token`` calls. ``model_served`` overrides the echoed request model.
    """

    tags: dict[str, str] = field(default_factory=dict)
    contains: str | None = None
    when: Callable[[LLMRequest], bool] | None = None
    content: str | dict[str, Any] | Responder = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    error: BaseException | type[BaseException] | None = None
    chunks: int = 1
    model_served: str | None = None
    finish_reason: str | None = None
    usage: TokenUsage | None = None
    times: int | None = None

    def matches(self, req: LLMRequest) -> bool:
        if any(req.tags.get(k) != v for k, v in self.tags.items()):
            return False
        if self.contains is not None and not any(
            self.contains in m.content for m in req.messages
        ):
            return False
        return self.when is None or self.when(req)


def default_model_info(model: str) -> ModelInfo:
    """A local model with tool calling, JSON schema output and a 131,072 context."""
    return ModelInfo(
        model_id=model,
        provider="scripted",
        capabilities={ModelCapability.FUNCTION_CALLING, ModelCapability.STRUCTURED_OUTPUT},
        max_context=131072,
        family="other",
        locality="local",
    )


class ScriptedLLM:
    """An ``LLMGateway`` that answers from a rule list, first match wins."""

    def __init__(
        self,
        rules: list[Rule] | None = None,
        *,
        default: Responder | None = None,
        models: dict[str, ModelInfo] | None = None,
    ) -> None:
        self.rules: list[Rule] = list(rules or [])
        self.default = default
        self.models: dict[str, ModelInfo] = dict(models or {})
        self.calls: list[LLMRequest] = []
        self._hits: dict[int, int] = {}

    def add(self, *rules: Rule) -> Self:
        self.rules.extend(rules)
        return self

    def capabilities(self, model: str) -> ModelInfo:
        return self.models.get(model) or default_model_info(model)

    def calls_matching(self, **tags: str) -> list[LLMRequest]:
        return [r for r in self.calls if all(r.tags.get(k) == v for k, v in tags.items())]

    def count(self, **tags: str) -> int:
        return len(self.calls_matching(**tags))

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        self.calls.append(req)
        rule = self._select(req)
        if rule is None:
            if self.default is None:
                raise UnscriptedRequest(
                    f"no rule matches the request for model {req.model!r}",
                    tags=dict(req.tags),
                )
            result = _to_result(self.default(req), req, Rule())
        else:
            if rule.error is not None:
                raise rule.error
            reply = rule.content(req) if callable(rule.content) else rule.content
            result = _to_result(reply, req, rule)
        chunks = rule.chunks if rule is not None else 1
        await _stream(result.content, chunks, on_token)
        return result

    def _select(self, req: LLMRequest) -> Rule | None:
        for index, rule in enumerate(self.rules):
            used = self._hits.get(index, 0)
            if rule.times is not None and used >= rule.times:
                continue
            if rule.matches(req):
                self._hits[index] = used + 1
                return rule
        return None


def _to_result(reply: Reply, req: LLMRequest, rule: Rule) -> LLMResult:
    if isinstance(reply, LLMResult):
        return reply
    content = reply if isinstance(reply, str) else json.dumps(reply, sort_keys=True)
    finish = rule.finish_reason or ("tool_calls" if rule.tool_calls else "stop")
    return LLMResult(
        content=content,
        tool_calls=list(rule.tool_calls),
        finish_reason=finish,
        usage=rule.usage or _estimate_usage(req, content),
        model_served=rule.model_served or req.model,
    )


def _estimate_usage(req: LLMRequest, content: str) -> TokenUsage:
    """Four characters per token: deterministic, so budget tests are stable."""
    prompt = sum(len(m.content) for m in req.messages) // 4
    completion = len(content) // 4
    return TokenUsage(
        prompt_tokens=prompt, completion_tokens=completion, total_tokens=prompt + completion
    )


def _split(text: str, n: int) -> list[str]:
    n = max(1, min(n, len(text)))
    size, extra = divmod(len(text), n)
    parts, start = [], 0
    for i in range(n):
        end = start + size + (1 if i < extra else 0)
        parts.append(text[start:end])
        start = end
    return parts


async def _stream(text: str, chunks: int, on_token: TokenCallback | None) -> None:
    if on_token is None or not text:
        return
    for part in _split(text, chunks):
        on_token(part)
        await asyncio.sleep(0)
