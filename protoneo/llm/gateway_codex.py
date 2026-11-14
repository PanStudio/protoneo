"""The ChatGPT subscription adapter for the gateway contract (architecture §13).

``CodexGateway`` serves routes named ``codex/<model>`` through the ChatGPT
Codex backend with the user's subscription login. It streams every call
(the backend requires it), forwards text deltas to ``on_token``, returns
native tool calls (rule 12), sends ``response_format`` as a JSON-schema text
format and validates the answer against it (rule 13), and rejects a response
whose served model is another model (rule 11). Codex models run in the cloud,
so ``capabilities`` reports locality ``cloud``.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import httpx
import jsonschema

from protoneo import __version__
from protoneo.llm.catalogs import (
    CODEX_MODELS_CACHE,
    OPENAI_SUBSCRIPTION_MODELS,
    load_codex_cli_models,
)
from protoneo.llm.codex_oauth import ORIGINATOR, CodexAuth
from protoneo.llm.codex_wire import CodexStreamError, StreamState, map_effort, request_body
from protoneo.llm.errors import sanitize_error_message
from protoneo.llm.gateway import TokenCallback
from protoneo.llm.gateway_litellm import ServedModelMismatch
from protoneo.llm.types import (
    LLMRequest,
    LLMResult,
    ModelCapability,
    ModelInfo,
    ModelTier,
)

__all__ = ["CODEX_PREFIX", "CodexCatalog", "CodexGateway", "codex_catalog", "is_codex_route"]

log = logging.getLogger(__name__)

CODEX_PREFIX = "codex/"
CODEX_URL = "https://chatgpt.com/backend-api/codex/responses"
TIMEOUT_S = 600.0
DEFAULT_CONTEXT = 272_000
INVALID_OUTPUT = "invalid_json_schema"
_SNAPSHOT = r"(?:-\d{4}-\d{2}-\d{2})?"


def is_codex_route(model: str) -> bool:
    return model.startswith(CODEX_PREFIX)


def codex_catalog() -> list[dict[str, Any]]:
    """Subscription models: the local Codex CLI cache, else the bundled fallback list."""
    return load_codex_cli_models() or [dict(m) for m in OPENAI_SUBSCRIPTION_MODELS]


class CodexCatalog:
    """``codex_catalog``, read again only once the Codex CLI cache file changes.

    The file is about half a megabyte of JSON and every ``capabilities`` call asks
    for the catalog, so a read that resolves a few routes parsed it each time.
    """

    def __init__(self, path: Path | None = None) -> None:
        self._path = path if path is not None else CODEX_MODELS_CACHE
        self._key: tuple[int, int] | None = None
        self._models: list[dict[str, Any]] | None = None

    def __call__(self) -> list[dict[str, Any]]:
        try:
            st = self._path.stat()
            key: tuple[int, int] | None = (st.st_mtime_ns, st.st_size)
        except OSError:
            key = None
        if self._models is None or key != self._key:
            self._models, self._key = codex_catalog(), key
        return self._models


def _info(route: str, entry: dict[str, Any] | None) -> ModelInfo:
    entry = entry or {}
    caps = {
        ModelCapability.STREAMING, ModelCapability.FUNCTION_CALLING,
        ModelCapability.STRUCTURED_OUTPUT, ModelCapability.VISION,
        ModelCapability.REASONING_CONTROL,
    }  # fmt: skip
    return ModelInfo(
        model_id=route, provider="openai_codex", capabilities=caps,
        max_context=int(entry.get("context_length") or DEFAULT_CONTEXT),
        display_name=str(entry.get("display_name") or route[len(CODEX_PREFIX):]),
        family="gpt", locality="cloud", tier=ModelTier.SUBSCRIPTION, runtime_location="cloud",
    )  # fmt: skip


class CodexGateway:
    """An ``LLMGateway`` for ``codex/<model>`` routes over a ChatGPT subscription."""

    def __init__(
        self,
        auth: CodexAuth,
        *,
        catalog: Callable[[], list[dict[str, Any]]] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        url: str = CODEX_URL,
        timeout_s: float = TIMEOUT_S,
    ) -> None:
        self.auth = auth
        self._catalog = catalog if catalog is not None else CodexCatalog()
        self._transport = transport
        self.url = url
        self.timeout_s = timeout_s

    def models(self) -> list[dict[str, Any]]:
        return [dict(m) for m in self._catalog()]

    def _entry(self, model: str) -> dict[str, Any] | None:
        return next((m for m in self._catalog() if m.get("id") == model), None)

    def capabilities(self, model: str) -> ModelInfo:
        return _info(model, self._entry(model.removeprefix(CODEX_PREFIX)))

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        if not is_codex_route(req.model):
            raise ValueError(f"{req.model!r} is not a codex/ route")
        model = req.model[len(CODEX_PREFIX):]
        entry = self._entry(model) or {}
        supported: Sequence[str] = entry.get("supported_reasoning_efforts") or ()
        body = request_body(req, model, map_effort(req.inference.reasoning_effort, supported))
        started = time.monotonic()
        state = await self._post(body, on_token)
        served = self._check_served(req.model, model, state.model)
        return LLMResult(
            content=state.content, tool_calls=state.calls,
            finish_reason=self._validated(req, state), usage=state.usage,
            model_served=served, latency_ms=int((time.monotonic() - started) * 1000),
        )  # fmt: skip

    async def _post(self, body: dict[str, Any], on_token: TokenCallback | None) -> StreamState:
        creds = await self.auth.credentials()
        timeout, transport = self.timeout_s, self._transport
        for attempt in (1, 2):
            state = StreamState(on_token)
            async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
                async with client.stream(
                    "POST", self.url, json=body, headers=_headers(creds.access, creds.account_id)
                ) as response:
                    if response.status_code == 401 and attempt == 1:
                        creds = await self.auth.credentials(force_refresh=True)
                        continue
                    if response.status_code != 200:
                        text = (await response.aread()).decode("utf-8", "replace")[:500]
                        raise ConnectionError(
                            f"Codex backend returned {response.status_code}: "
                            f"{sanitize_error_message(text)}"
                        )
                    async for line in response.aiter_lines():
                        state.feed_line(line)
            if state.status == "pending":
                raise CodexStreamError("the Codex stream ended before the response completed")
            return state
        raise AssertionError("unreachable")

    def _check_served(self, route: str, model: str, served: str | None) -> str:
        """The served route name. A different model raises ``ServedModelMismatch`` (rule 11)."""
        if served is None or served == model:
            return route
        if re.fullmatch(re.escape(model) + _SNAPSHOT, served):
            log.debug("%s served snapshot %s", route, served)
            return route
        raise ServedModelMismatch(
            f"the Codex backend served {served!r} instead of the requested {model!r}"
        )

    def _validated(self, req: LLMRequest, state: StreamState) -> str:
        """The finish reason, ``invalid_json_schema`` when the answer breaks its schema."""
        fmt = req.response_format
        if fmt is None or state.calls:
            return state.finish_reason
        try:
            jsonschema.validate(json.loads(state.content), fmt.json_schema)
        except (json.JSONDecodeError, jsonschema.ValidationError) as exc:
            log.warning("%s answer breaks schema %s: %s", req.model, fmt.name, str(exc)[:200])
            return INVALID_OUTPUT
        return state.finish_reason


def _headers(token: str, account_id: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}", "chatgpt-account-id": account_id,
        "originator": ORIGINATOR, "OpenAI-Beta": "responses=experimental",
        "Accept": "text/event-stream", "Content-Type": "application/json",
        "User-Agent": f"protoneo/{__version__}",
    }  # fmt: skip
