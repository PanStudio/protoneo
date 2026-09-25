"""Access control for the local server (architecture §17, D-11).

The server holds one 256-bit token in ``$PROTONEO_HOME/token`` (mode 0600).
Every ``/api`` request presents it as ``Authorization: Bearer <token>`` or as
the ``protoneo_session`` cookie. A WebSocket may also pass ``?token=``,
because browsers cannot set headers on a WebSocket. A page load with
``?token=`` exchanges the token for the HttpOnly, SameSite=Strict cookie and
redirects to the same URL without it.
"""

from __future__ import annotations

import hmac
import os
import secrets
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

from fastapi import HTTPException, WebSocketException
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

__all__ = [
    "COOKIE_NAME",
    "AuthMiddleware",
    "authorize_websocket",
    "load_or_create_token",
    "require_token",
    "token_matches",
]

COOKIE_NAME = "protoneo_session"
TOKEN_FILE = "token"
_COOKIE_MAX_AGE = 30 * 24 * 3600
_WS_POLICY_VIOLATION = 1008


def load_or_create_token(home: Path) -> str:
    """The server token, generated on first start with mode 0600."""
    path = home / TOKEN_FILE
    home.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        path.chmod(0o600)
        token = path.read_text(encoding="utf-8").strip()
        if len(token) < 32:
            raise SystemExit(f"{path} holds no usable token; delete it to generate one") from None
        return token
    token = secrets.token_urlsafe(32)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(token + "\n")
    return token


def token_matches(expected: str, presented: str | None) -> bool:
    """Constant-time comparison of a presented token."""
    if not presented:
        return False
    return hmac.compare_digest(expected.encode(), presented.encode())


def _presented(conn: HTTPConnection, *, allow_query: bool) -> str | None:
    header = conn.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() == "bearer" and value.strip():
        return value.strip()
    cookie = conn.cookies.get(COOKIE_NAME)
    if cookie:
        return cookie
    return conn.query_params.get("token") if allow_query else None


def _authorized(conn: HTTPConnection, expected: str | None = None) -> bool:
    token: str = conn.app.state.token if expected is None else expected
    presented = _presented(conn, allow_query=conn.scope["type"] == "websocket")
    return token_matches(token, presented)


async def require_token(conn: HTTPConnection) -> None:
    """FastAPI dependency guarding every ``/api/v1`` route, HTTP and WebSocket alike."""
    if _authorized(conn):
        return
    if conn.scope["type"] == "websocket":
        raise WebSocketException(code=_WS_POLICY_VIOLATION, reason="missing or invalid token")
    raise HTTPException(
        status_code=401, detail="missing or invalid token", headers={"WWW-Authenticate": "Bearer"}
    )


async def authorize_websocket(conn: HTTPConnection) -> bool:
    """For WebSocket handlers outside the guarded router: True when the token is valid."""
    return _authorized(conn)


def _unauthorized() -> JSONResponse:
    body = {
        "type": "urn:protoneo:error:unauthorized",
        "title": "Unauthorized",
        "status": 401,
        "detail": "missing or invalid token",
    }
    return JSONResponse(
        body, status_code=401, media_type="application/problem+json",
        headers={"WWW-Authenticate": "Bearer"},
    )  # fmt: skip


def _is_api(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


class AuthMiddleware:
    """Guards every ``/api`` path (the legacy routes included) and runs the token exchange.

    ``/api/v1`` routes also carry ``require_token`` so the guard shows in OpenAPI;
    this layer covers the mounted legacy app, whose routes cannot take it.
    """

    def __init__(self, app: ASGIApp, *, token: str) -> None:
        self.app = app
        self.token = token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        conn = HTTPConnection(scope)
        path: str = scope["path"]
        if _is_api(path):
            if _authorized(conn, self.token):
                if scope["type"] == "http" and self._needs_cookie(conn):
                    send = _adding_cookie(send, self.token)
                await self.app(scope, receive, send)
            elif scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": _WS_POLICY_VIOLATION})
            else:
                await _unauthorized()(scope, receive, send)
            return
        if scope["type"] == "http" and "token" in conn.query_params:
            await self._exchange(conn)(scope, receive, send)
            return
        await self.app(scope, receive, send)

    def _needs_cookie(self, conn: HTTPConnection) -> bool:
        """A bearer-authenticated request that holds no valid session cookie.

        The response then sets the cookie, so a client that never loads
        ``/?token=`` (the Vite dev server) keeps a session its WebSocket can use.
        """
        scheme, _, value = conn.headers.get("authorization", "").partition(" ")
        bearer = scheme.lower() == "bearer" and bool(value.strip())
        return bearer and not token_matches(self.token, conn.cookies.get(COOKIE_NAME))

    def _exchange(self, conn: HTTPConnection) -> JSONResponse | RedirectResponse:
        presented = conn.query_params.get("token")
        if not token_matches(self.token, presented):
            return _unauthorized()
        pairs = parse_qsl(conn.url.query, keep_blank_values=True)
        query = urlencode([(k, v) for k, v in pairs if k != "token"])
        target = conn.url.path + (f"?{query}" if query else "")
        response = RedirectResponse(target, status_code=303)
        _set_session_cookie(response, presented or "")
        return response


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME, token, max_age=_COOKIE_MAX_AGE, path="/", httponly=True, samesite="strict"
    )


def _adding_cookie(send: Send, token: str) -> Send:
    """``send`` with the session cookie added to the response headers."""
    carrier = Response()
    _set_session_cookie(carrier, token)
    cookie = [(k, v) for k, v in carrier.raw_headers if k == b"set-cookie"]

    async def wrapped(message: Message) -> None:
        if message["type"] == "http.response.start":
            message = {**message, "headers": [*message.get("headers", []), *cookie]}
        await send(message)

    return wrapped
