"""Interactive subscription login flows driven from the UI.

``LoginFlows.start`` creates a PKCE flow and returns its authorize URL. If a
one-shot listener can bind the registered redirect address (127.0.0.1:1455)
the flow is in ``callback`` mode: the browser lands on the listener, which
completes the exchange itself. Otherwise the flow is in ``paste`` mode and the
user pastes the redirect URL (or the code) into the UI, which calls
``complete``. Either mode accepts a paste, so a browser on another machine
still works. Flows live in memory and expire after ``ttl_s``.
"""

from __future__ import annotations

import asyncio
import contextlib
import html
import logging
import secrets
import time
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, urlparse

from protoneo.core.errors import LoginFailed, NotFound
from protoneo.llm.codex_oauth import (
    CODEX_PROVIDER,
    CodexAuth,
    Pkce,
    authorize_url,
    new_pkce,
    parse_code_input,
)

__all__ = ["FlowMode", "FlowState", "LoginFlow", "LoginFlows"]

log = logging.getLogger(__name__)

FlowMode = Literal["callback", "paste"]
FlowState = Literal["pending", "complete", "failed"]
CALLBACK_HOST = "127.0.0.1"
CALLBACK_PORT = 1455
CALLBACK_PATH = "/auth/callback"
FLOW_TTL_S = 600.0
_PAGE = (
    "<!doctype html><meta charset=utf-8><title>ProtoNeo login</title>"
    "<body style='font-family:sans-serif;margin:3em'><p>{}</p></body>"
)


@dataclass
class LoginFlow:
    flow_id: str
    provider: str
    pkce: Pkce
    authorize_url: str
    mode: FlowMode
    created_at: float
    state: FlowState = "pending"
    error: str | None = None


class LoginFlows:
    """The login flows of one server. Construct once per kernel and ``close`` it."""

    def __init__(
        self,
        auth: CodexAuth,
        *,
        host: str = CALLBACK_HOST,
        port: int = CALLBACK_PORT,
        ttl_s: float = FLOW_TTL_S,
    ) -> None:
        self.auth = auth
        self._host, self._port, self._ttl = host, port, ttl_s
        self._flows: dict[str, LoginFlow] = {}
        self._server: asyncio.Server | None = None
        self._listening_for: str | None = None
        self._expiry: asyncio.Task[None] | None = None

    async def start(self, provider: str) -> LoginFlow:
        if provider != CODEX_PROVIDER:
            raise NotFound(f"no login flow for provider {provider!r}", providers=[CODEX_PROVIDER])
        self._forget_expired()
        await self._stop_listener()
        pkce = new_pkce()
        flow = LoginFlow(
            flow_id=secrets.token_urlsafe(12), provider=provider, pkce=pkce,
            authorize_url=authorize_url(pkce), mode="paste", created_at=time.monotonic(),
        )  # fmt: skip
        self._flows[flow.flow_id] = flow
        if await self._listen(flow.flow_id):
            flow.mode = "callback"
        return flow

    def get(self, provider: str, flow_id: str) -> LoginFlow:
        self._forget_expired()
        flow = self._flows.get(flow_id)
        if flow is None or flow.provider != provider:
            raise NotFound(f"no login flow {flow_id!r} for {provider!r}; start a new login")
        return flow

    async def complete(self, provider: str, flow_id: str, code_or_url: str) -> LoginFlow:
        """Finish a flow from a pasted redirect URL or code."""
        flow = self.get(provider, flow_id)
        if flow.state == "complete":
            return flow
        code, state = parse_code_input(code_or_url)
        await self._finish(flow, code, state)
        if flow.state == "failed":
            raise LoginFailed(flow.error or "login failed", flow_id=flow.flow_id)
        return flow

    async def close(self) -> None:
        await self._stop_listener()
        self._flows.clear()

    # Completion

    async def _finish(self, flow: LoginFlow, code: str, state: str | None) -> None:
        if state is not None and state != flow.pkce.state:
            flow.state, flow.error = "failed", "the login state does not match; start again"
        else:
            try:
                await self.auth.exchange(code, flow.pkce.verifier)
                flow.state, flow.error = "complete", None
            except LoginFailed as exc:
                flow.state, flow.error = "failed", exc.detail
        if self._listening_for == flow.flow_id:
            await self._stop_listener()

    def _forget_expired(self) -> None:
        now = time.monotonic()
        for flow_id in [f for f, v in self._flows.items() if now - v.created_at > self._ttl]:
            del self._flows[flow_id]

    # The one-shot callback listener

    async def _listen(self, flow_id: str) -> bool:
        try:
            self._server = await asyncio.start_server(self._handle, self._host, self._port)
        except Exception as exc:  # port taken, or sockets unavailable
            log.info("login callback listener unavailable, using paste mode: %s", exc)
            return False
        self._listening_for = flow_id
        self._expiry = asyncio.get_running_loop().create_task(self._expire_listener(flow_id))
        return True

    async def _expire_listener(self, flow_id: str) -> None:
        await asyncio.sleep(self._ttl)
        flow = self._flows.get(flow_id)
        if flow is not None and flow.state == "pending":
            flow.state, flow.error = "failed", "the login expired; start again"
        if self._listening_for == flow_id:
            await self._stop_listener(from_expiry=True)

    async def _stop_listener(self, *, from_expiry: bool = False) -> None:
        server, self._server, self._listening_for = self._server, None, None
        if server is not None:
            server.close()
        expiry, self._expiry = self._expiry, None
        if expiry is not None and not from_expiry:
            expiry.cancel()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            status, message = await self._callback(reader)
            body = _PAGE.format(html.escape(message)).encode()
            head = (
                f"HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\n"
                f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
            )
            writer.write(head.encode() + body)
            await writer.drain()
        except (ConnectionError, asyncio.IncompleteReadError, TimeoutError):
            pass
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def _callback(self, reader: asyncio.StreamReader) -> tuple[str, str]:
        request = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10)
        parts = request.split(b"\r\n", 1)[0].decode("latin-1").split(" ")
        return await self.handle_callback(parts[1] if len(parts) >= 2 else "")

    async def handle_callback(self, target: str) -> tuple[str, str]:
        """``(status line, message)`` for one request to the listener."""
        parsed = urlparse(target)
        flow = self._flows.get(self._listening_for or "")
        if parsed.path != CALLBACK_PATH or flow is None:
            return "404 Not Found", "This address only accepts the ProtoNeo login callback."
        query = parse_qs(parsed.query)
        code = (query.get("code") or [""])[0]
        if not code:
            error = (query.get("error_description") or query.get("error") or ["no code"])[0]
            flow.state, flow.error = "failed", f"the provider returned no code: {error}"
            await self._stop_listener()
            return "400 Bad Request", f"Login failed: {flow.error}"
        await self._finish(flow, code, (query.get("state") or [""])[0])
        if flow.state == "complete":
            return "200 OK", "Login complete. You can close this window and return to ProtoNeo."
        return "400 Bad Request", f"Login failed: {flow.error}"
