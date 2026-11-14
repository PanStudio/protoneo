"""The GitHub Copilot subscription adapter for the gateway contract (architecture §13).

``CopilotSdkGateway`` serves ``copilot/<model>`` routes through GitHub's Python
Copilot SDK as the account signed in with ``copilot login``. ProtoNeo reads no
token: GitHub token variables are removed from the runtime's environment so
only a signed-in user can authenticate it.

Every call is one generation in a session of its own, which is deleted
afterwards. The session replaces Copilot's system prompt, has an empty tool
list, refuses every permission request, and runs from an empty directory in
the SDK's isolated mode, which leaves memory, skills and config discovery off.
"""

from __future__ import annotations

import asyncio
import logging
import os
import tempfile
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from copilot import CopilotClient, JsonRpcError
from copilot.generated.rpc import PermissionDecisionReject

from protoneo.core.errors import ContextBudgetExceeded, GatewayUnavailable, LoginRequired
from protoneo.llm.auth_store import AuthStatus
from protoneo.llm.errors import sanitize_error_message
from protoneo.llm.gateway import TokenCallback
from protoneo.llm.model_identity import model_family
from protoneo.llm.sdk_common import Expiring, checked_served, request_effort, split_messages
from protoneo.llm.types import (
    LLMRequest,
    LLMResult,
    ModelCapability,
    ModelInfo,
    ModelTier,
    TokenUsage,
)

__all__ = ["COPILOT_PREFIX", "COPILOT_PROVIDER", "CopilotSdkGateway"]

log = logging.getLogger(__name__)

COPILOT_PREFIX = "copilot/"
COPILOT_PROVIDER = "github_copilot"
LOGIN_COMMAND = "copilot login"
LOGIN_MESSAGE = f"GitHub Copilot is not signed in here. Run `{LOGIN_COMMAND}`, then retry."
TIMEOUT_S = 600.0
DEFAULT_CONTEXT = 128_000
_STATUS_TTL_S = 30.0
_CATALOG_TTL_S = 600.0
# ``auto`` picks a different model per request, which rule 11 rejects.
_AUTO_MODEL = "auto"
_TOKEN_VARS = frozenset({
    "COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN",
    "GITHUB_ENTERPRISE_TOKEN",
})  # fmt: skip

ClientFactory = Callable[[], Any]


def _new_client() -> CopilotClient:
    # The isolated mode needs a storage root; the login lives under this one.
    home = os.environ.get("COPILOT_HOME") or str(Path.home() / ".copilot")
    env = {k: v for k, v in os.environ.items() if k not in _TOKEN_VARS}
    return CopilotClient(
        use_logged_in_user=True, mode="empty", base_directory=home, env=env, log_level="error"
    )


def _refuse(*_: Any) -> PermissionDecisionReject:
    return PermissionDecisionReject(feedback="ProtoNeo sessions have no tools.")


def _session_failure(kind: str, message: str) -> Exception:
    detail = sanitize_error_message(message)[:500]
    if kind in ("authentication", "authorization"):
        return LoginRequired(LOGIN_MESSAGE)
    if kind == "context_limit":
        return ContextBudgetExceeded(f"GitHub Copilot context limit: {detail}")
    if kind in ("rate_limit", "quota"):
        return ConnectionError(f"GitHub Copilot {kind}: {detail}")
    return GatewayUnavailable(f"the Copilot route failed ({kind}): {detail}")


def _entry(model: Any) -> dict[str, Any]:
    caps = model.capabilities
    limits = caps.limits if caps else None
    supports = caps.supports if caps else None
    return {
        "id": model.id, "display_name": model.name or model.id,
        "context_length": limits.max_context_window_tokens if limits else None,
        "supports_effort": bool(supports and supports.reasoning_effort),
    }  # fmt: skip


class _Turn:
    """What one session's events produced."""

    def __init__(self, on_token: TokenCallback | None) -> None:
        self.on_token = on_token
        self.done = asyncio.Event()
        self.deltas: list[str] = []
        self.content = ""
        self.served: str | None = None
        self.usage = TokenUsage()
        self.finish_reason = "stop"
        self.error: Exception | None = None

    def feed(self, event: Any) -> None:
        kind = getattr(event.type, "value", event.type)
        data = event.data
        if kind == "assistant.message_delta":
            self.deltas.append(data.delta_content)
            if self.on_token is not None:
                self.on_token(data.delta_content)
        elif kind == "assistant.message":
            self.content = data.content or self.content
            self.served = self.served or data.model
        elif kind == "assistant.usage":
            self._usage(data)
        elif kind == "session.error":
            self.error = _session_failure(str(data.error_type), str(data.message))
            self.done.set()
        elif kind == "session.idle":
            self.done.set()

    def _usage(self, data: Any) -> None:
        self.served = data.model or self.served
        prompt, completion = int(data.input_tokens or 0), int(data.output_tokens or 0)
        self.usage = TokenUsage(
            prompt_tokens=prompt, completion_tokens=completion,
            reasoning_tokens=int(data.reasoning_tokens or 0), total_tokens=prompt + completion,
        )  # fmt: skip
        if data.finish_reason == "length":
            self.finish_reason = "length"


class CopilotSdkGateway:
    """An ``LLMGateway`` for ``copilot/<model>`` routes over the signed-in Copilot account."""

    provider = COPILOT_PROVIDER
    prefix = COPILOT_PREFIX
    login_command = LOGIN_COMMAND

    def __init__(
        self,
        *,
        declared: Mapping[str, ModelInfo] | None = None,
        client_factory: ClientFactory = _new_client,
        timeout_s: float = TIMEOUT_S,
    ) -> None:
        self._declared = dict(declared or {})
        self._client_factory = client_factory
        self.timeout_s = timeout_s
        self._status: Expiring[AuthStatus] = Expiring(_STATUS_TTL_S, self._read_status)
        self._catalog: Expiring[list[dict[str, Any]]] = Expiring(_CATALOG_TTL_S, self._read_catalog)

    async def status(self, *, fresh: bool = False) -> AuthStatus:
        """The machine's login; ``fresh`` re-reads it instead of using the last answer."""
        return await self._status.get(fresh=fresh)

    async def models(self) -> list[dict[str, Any]]:
        return await self._catalog.get()

    def _listed(self, bare: str) -> dict[str, Any]:
        return next((m for m in self._catalog.peek() or [] if m["id"] == bare), {})

    def capabilities(self, model: str) -> ModelInfo:
        bare = model.removeprefix(COPILOT_PREFIX)
        entry, declared = self._listed(bare), self._declared.get(model)
        context = declared.max_context if declared else entry.get("context_length")
        caps = {ModelCapability.STREAMING, ModelCapability.STRUCTURED_OUTPUT}
        if entry.get("supports_effort"):
            caps.add(ModelCapability.REASONING_CONTROL)
        return ModelInfo(
            model_id=model, provider=COPILOT_PROVIDER, family=model_family(bare),
            capabilities=caps, max_context=int(context or DEFAULT_CONTEXT),
            display_name=str(entry.get("display_name") or bare),
            locality="cloud", tier=ModelTier.SUBSCRIPTION, runtime_location="cloud",
        )  # fmt: skip

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        if not req.model.startswith(COPILOT_PREFIX):
            raise ValueError(f"{req.model!r} is not a copilot/ route")
        model = req.model[len(COPILOT_PREFIX):]
        system, prompt = split_messages(req)
        await self.models()
        effort = request_effort(req) if self._listed(model).get("supports_effort") else None
        schema = req.response_format.json_schema if req.response_format else None
        turn = _Turn(on_token)
        started = time.monotonic()
        client = self._client_factory()
        try:
            await self._start_signed_in(client)
            with tempfile.TemporaryDirectory(prefix="protoneo-copilot-") as cwd:
                await self._run_session(client, model, system, prompt, schema, effort, cwd, turn)
        except JsonRpcError as exc:
            raise self._rpc_failure(model, exc) from exc
        finally:
            await self._stop(client)
        if turn.error is not None:
            raise turn.error
        return LLMResult(
            content=turn.content or "".join(turn.deltas), finish_reason=turn.finish_reason,
            usage=turn.usage, model_served=checked_served(req.model, model, turn.served),
            latency_ms=int((time.monotonic() - started) * 1000),
        )  # fmt: skip

    async def _start_signed_in(self, client: Any) -> None:
        await client.start()
        status = await client.get_auth_status()
        if not status.isAuthenticated:
            raise LoginRequired(LOGIN_MESSAGE)

    async def _run_session(
        self, client: Any, model: str, system: str, prompt: str,
        schema: dict[str, Any] | None, effort: str | None, cwd: str, turn: _Turn,
    ) -> None:  # fmt: skip
        session = await client.create_session(
            model=model, streaming=True, available_tools=[], working_directory=cwd,
            system_message={"mode": "replace", "content": system},
            on_permission_request=_refuse, reasoning_effort=effort,
        )  # fmt: skip
        session_id = session.session_id
        try:
            session.on(turn.feed)
            await session.send(prompt, response_schema=schema)
            async with asyncio.timeout(self.timeout_s):
                await turn.done.wait()
        finally:
            await session.disconnect()
            await client.delete_session(session_id)

    def _rpc_failure(self, model: str, exc: JsonRpcError) -> Exception:
        return GatewayUnavailable(
            f"the Copilot runtime refused {model!r}: {sanitize_error_message(exc)[:500]}"
        )

    async def _stop(self, client: Any) -> None:
        try:
            await client.stop()
        except Exception as exc:  # a stop failure must not replace the call's own outcome
            log.debug("stopping the Copilot client failed: %s", exc)
            await client.force_stop()

    async def _read_status(self) -> AuthStatus:
        signed_out = AuthStatus(
            provider=COPILOT_PROVIDER, display_name="GitHub Copilot subscription", logged_in=False
        )
        client = self._client_factory()
        try:
            await client.start()
            status = await client.get_auth_status()
        except (JsonRpcError, OSError, RuntimeError) as exc:
            log.warning("reading the Copilot login failed: %s", exc)
            return signed_out
        finally:
            await self._stop(client)
        if not status.isAuthenticated:
            return signed_out
        return signed_out.model_copy(update={"logged_in": True, "account_email": status.login})

    async def _read_catalog(self) -> list[dict[str, Any]]:
        client = self._client_factory()
        try:
            await self._start_signed_in(client)
            listed = await client.list_models()
        except (JsonRpcError, LoginRequired, OSError, RuntimeError) as exc:
            log.warning("listing Copilot models failed: %s", exc)
            return []
        finally:
            await self._stop(client)
        return [
            _entry(m) for m in listed
            if m.id != _AUTO_MODEL and (m.policy is None or m.policy.state == "enabled")
        ]  # fmt: skip
