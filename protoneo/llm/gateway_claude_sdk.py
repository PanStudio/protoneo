"""The Claude subscription adapter for the gateway contract (architecture §13).

``ClaudeSdkGateway`` serves ``claude/<model>`` routes through the Claude Agent
SDK with the machine's own ``claude`` login. ProtoNeo reads no token: the CLI
owns the credential, and API-key variables are blanked so a key in the
environment cannot replace the subscription.

Every call is one generation. The CLI runs with no tools, one turn, no MCP
servers, no settings, no slash commands and no saved session, from an empty
directory. The only tool it can hold is the inert ``StructuredOutput`` the
``--json-schema`` flag adds, which acts on nothing.

The CLI asks for another model turn when that tool's arguments miss the schema
or the model answers in plain text instead. With one turn the run then stops
without an answer, so the adapter returns what the model did write as the raw
answer and the kernel's contract validation decides, as it does for every other
route (rule 13).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import tempfile
import time
from collections.abc import AsyncIterator, Callable, Mapping
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ClaudeSDKError,
    CLINotFoundError,
    ResultMessage,
    StreamEvent,
    TextBlock,
    ToolUseBlock,
    query,
)

from protoneo.core.errors import GatewayUnavailable, LoginRequired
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

__all__ = ["CLAUDE_PREFIX", "CLAUDE_PROVIDER", "ClaudeSdkGateway", "one_turn_options"]

log = logging.getLogger(__name__)

CLAUDE_PREFIX = "claude/"
CLAUDE_PROVIDER = "claude_code"
LOGIN_COMMAND = "claude auth login"
LOGIN_MESSAGE = f"Claude is not logged in on this machine. Run `{LOGIN_COMMAND}`, then retry."
TIMEOUT_S = 600.0
DEFAULT_CONTEXT = 200_000
_STATUS_TTL_S = 30.0
_CATALOG_TTL_S = 600.0
# The CLI marks a reply it wrote itself with this model name; no model ran.
_SYNTHETIC = "<synthetic>"
_STRUCTURED_TOOL = "StructuredOutput"
_MAX_TURNS = "error_max_turns"
# An API key outranks the login, and the background calls are extra generations.
_CLI_ENV = {
    "ANTHROPIC_API_KEY": "", "ANTHROPIC_AUTH_TOKEN": "",
    "DISABLE_NON_ESSENTIAL_MODEL_CALLS": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
}  # fmt: skip

QueryFn = Callable[..., AsyncIterator[Any]]


def _cli_path() -> str:
    path = shutil.which("claude")
    if path is None:
        raise GatewayUnavailable("Claude Code is not installed on this machine")
    return path


def one_turn_options(
    model: str,
    system: str,
    *,
    cwd: str,
    cli: str,
    schema: dict[str, Any] | None,
    effort: str | None,
) -> ClaudeAgentOptions:
    """The options for one generation that cannot act on the machine."""
    options = ClaudeAgentOptions(
        model=model, system_prompt=system, tools=[], allowed_tools=[], max_turns=1,
        permission_mode="dontAsk", setting_sources=[], strict_mcp_config=True, mcp_servers={},
        cwd=cwd, cli_path=cli, include_partial_messages=True, env=dict(_CLI_ENV),
        extra_args={"disable-slash-commands": None, "no-session-persistence": None},
    )  # fmt: skip
    if schema is not None:
        options.output_format = {"type": "json_schema", "schema": schema}
    if effort is not None:
        options.effort = effort  # type: ignore[assignment]  # validated by request_effort
    return options


def _failure(code: str, text: str) -> Exception:
    detail = sanitize_error_message(text)[:500]
    if code == "authentication_failed":
        return LoginRequired(LOGIN_MESSAGE)
    if code in ("rate_limit", "server_error"):
        return ConnectionError(f"Claude {code}: {detail}")
    return GatewayUnavailable(f"the Claude route failed ({code}): {detail}")


class _Run:
    """What one SDK stream produced."""

    def __init__(self, on_token: TokenCallback | None, structured: bool) -> None:
        self.on_token = on_token
        self.structured = structured
        self.served: str | None = None
        self.text: list[str] = []
        self.error: tuple[str, str] | None = None
        self.result: ResultMessage | None = None
        self.structured_input: dict[str, Any] | None = None

    def feed(self, message: Any) -> None:
        if isinstance(message, StreamEvent):
            self._stream(message.event)
        elif isinstance(message, AssistantMessage):
            self._assistant(message)
        elif isinstance(message, ResultMessage):
            self.result = message

    def _stream(self, event: dict[str, Any]) -> None:
        if event.get("type") != "content_block_delta" or self.on_token is None:
            return
        delta = event.get("delta") or {}
        key = "partial_json" if self.structured else "text"
        wanted = "input_json_delta" if self.structured else "text_delta"
        if delta.get("type") == wanted and delta.get(key):
            self.on_token(delta[key])

    def _assistant(self, message: AssistantMessage) -> None:
        text = "".join(b.text for b in message.content if isinstance(b, TextBlock))
        for block in message.content:
            if isinstance(block, ToolUseBlock) and block.name == _STRUCTURED_TOOL:
                self.structured_input = block.input
        if message.error is not None:
            self.error = (str(message.error), text)
        if message.model != _SYNTHETIC:
            self.served = message.model
            self.text.append(text)

    def _unvalidated_answer(self) -> str:
        """What the model wrote when one turn left the CLI no retry, or an empty string."""
        if self.result is None or self.result.subtype != _MAX_TURNS:
            return ""
        if self.structured_input is not None:
            return json.dumps(self.structured_input)
        return "".join(self.text)

    def answered_at_turn_limit(self) -> bool:
        return bool(self._unvalidated_answer())

    def content(self) -> str:
        result = self.result
        if unvalidated := self._unvalidated_answer():
            return unvalidated
        if result is not None and result.result:
            return result.result
        if result is not None and result.structured_output is not None:
            return json.dumps(result.structured_output)
        return "".join(self.text)

    def finish_reason(self) -> str:
        return "length" if self.result and self.result.stop_reason == "max_tokens" else "stop"

    def usage(self) -> TokenUsage:
        raw = (self.result.usage if self.result else None) or {}
        prompt = sum(
            int(raw.get(k) or 0)
            for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        )
        completion = int(raw.get("output_tokens") or 0)
        thinking = int((raw.get("output_tokens_details") or {}).get("thinking_tokens") or 0)
        return TokenUsage(
            prompt_tokens=prompt, completion_tokens=completion, reasoning_tokens=thinking,
            total_tokens=prompt + completion,
        )  # fmt: skip

    def check(self) -> None:
        """Raise the named error for a stream that did not end in a real answer."""
        if self.error is not None:
            raise _failure(*self.error)
        if self.result is None:
            raise ConnectionError("the Claude SDK ended without a result")
        if self._unvalidated_answer():
            return
        if self.result.is_error or self.result.subtype != "success":
            errors = "; ".join(self.result.errors or []) or str(self.result.result or "")
            raise _failure(self.result.subtype, errors)
        if self.served is None:
            raise GatewayUnavailable(
                f"the Claude CLI answered without calling a model: {self.content()[:200]}"
            )


def _catalog_entries(info: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """One entry per concrete model; aliases such as ``sonnet`` cannot pass rule 11."""
    entries: dict[str, dict[str, Any]] = {}
    for row in (info or {}).get("models") or []:
        model = str(row.get("resolvedModel") or row.get("value") or "")
        if model.startswith("claude-") and model not in entries:
            entries[model] = {
                "id": model, "display_name": str(row.get("displayName") or model),
                "supported_reasoning_efforts": list(row.get("supportedEffortLevels") or []),
            }  # fmt: skip
    return list(entries.values())


class ClaudeSdkGateway:
    """An ``LLMGateway`` for ``claude/<model>`` routes over the machine's Claude login."""

    provider = CLAUDE_PROVIDER
    prefix = CLAUDE_PREFIX
    login_command = LOGIN_COMMAND

    def __init__(
        self,
        *,
        declared: Mapping[str, ModelInfo] | None = None,
        query_fn: QueryFn = query,
        timeout_s: float = TIMEOUT_S,
    ) -> None:
        self._declared = dict(declared or {})
        self._query = query_fn
        self.timeout_s = timeout_s
        self._status: Expiring[AuthStatus] = Expiring(_STATUS_TTL_S, self._read_status)
        self._catalog: Expiring[list[dict[str, Any]]] = Expiring(_CATALOG_TTL_S, self._read_catalog)

    def declare(self, model_info: Mapping[str, ModelInfo]) -> None:
        """Add the declared context windows of another lineup's routes."""
        self._declared.update(model_info)

    async def status(self, *, fresh: bool = False) -> AuthStatus:
        """The machine's login; ``fresh`` re-reads it instead of using the last answer."""
        return await self._status.get(fresh=fresh)

    async def models(self) -> list[dict[str, Any]]:
        return await self._catalog.get()

    def capabilities(self, model: str) -> ModelInfo:
        bare = model.removeprefix(CLAUDE_PREFIX)
        entry = next((m for m in self._catalog.peek() or [] if m["id"] == bare), {})
        declared = self._declared.get(model)
        return ModelInfo(
            model_id=model, provider=CLAUDE_PROVIDER, family=model_family(bare),
            capabilities={
                ModelCapability.STREAMING, ModelCapability.STRUCTURED_OUTPUT,
                ModelCapability.REASONING_CONTROL,
            },
            max_context=declared.max_context if declared else DEFAULT_CONTEXT,
            display_name=str(entry.get("display_name") or bare),
            locality="cloud", tier=ModelTier.SUBSCRIPTION, runtime_location="cloud",
        )  # fmt: skip

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        if not req.model.startswith(CLAUDE_PREFIX):
            raise ValueError(f"{req.model!r} is not a claude/ route")
        model = req.model[len(CLAUDE_PREFIX):]
        system, prompt = split_messages(req)
        # The CLI runs a prompt that starts with a slash as a local command.
        prompt = f"\n{prompt}" if prompt.startswith("/") else prompt
        schema = req.response_format.json_schema if req.response_format else None
        run = _Run(on_token, schema is not None)
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="protoneo-claude-") as cwd:
            options = one_turn_options(
                model, system, cwd=cwd, cli=_cli_path(), schema=schema,
                effort=request_effort(req),
            )  # fmt: skip
            await self._drive(prompt, options, run)
        run.check()
        return LLMResult(
            content=run.content(), finish_reason=run.finish_reason(), usage=run.usage(),
            model_served=checked_served(req.model, model, run.served),
            latency_ms=int((time.monotonic() - started) * 1000),
        )  # fmt: skip

    async def _drive(self, prompt: str, options: ClaudeAgentOptions, run: _Run) -> None:
        try:
            async with asyncio.timeout(self.timeout_s):
                async for message in self._query(prompt=prompt, options=options):
                    run.feed(message)
        except CLINotFoundError as exc:
            raise GatewayUnavailable("Claude Code is not installed on this machine") from exc
        except ClaudeSDKError as exc:
            # The CLI exits non-zero after a failed result; the stream already named why.
            if run.error is None and not run.answered_at_turn_limit():
                raise ConnectionError(sanitize_error_message(exc)[:500]) from exc

    async def _read_status(self) -> AuthStatus:
        signed_out = AuthStatus(
            provider=CLAUDE_PROVIDER, display_name="Claude subscription", logged_in=False
        )
        cli = shutil.which("claude")
        if cli is None:
            return signed_out
        try:
            process = await asyncio.create_subprocess_exec(
                cli, "auth", "status", "--json", env={**os.environ, **_CLI_ENV},
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            )  # fmt: skip
            out, _ = await asyncio.wait_for(process.communicate(), 20)
            data = json.loads(out or b"{}")
        except (OSError, TimeoutError, ValueError) as exc:
            log.warning("claude auth status failed: %s", exc)
            return signed_out
        if data.get("loggedIn") is not True:
            return signed_out
        return signed_out.model_copy(update={
            "logged_in": True, "account_email": data.get("email"),
            "plan": data.get("subscriptionType"), "expires_at": data.get("loginExpiresAt"),
        })  # fmt: skip

    async def _read_catalog(self) -> list[dict[str, Any]]:
        """Models from the CLI's initialize handshake, which runs no generation."""
        client: ClaudeSDKClient | None = None
        try:
            with tempfile.TemporaryDirectory(prefix="protoneo-claude-") as cwd:
                options = one_turn_options(
                    "default", "", cwd=cwd, cli=_cli_path(), schema=None, effort=None
                )
                client = ClaudeSDKClient(options)
                await client.connect()
                return _catalog_entries(await client.get_server_info())
        except (ClaudeSDKError, GatewayUnavailable, OSError) as exc:
            log.warning("listing Claude models failed: %s", exc)
            return []
        finally:
            if client is not None:
                await client.disconnect()
