"""Same-origin CORS by default (architecture §17, D-11).

``PROTONEO_CORS_ORIGINS`` is an explicit, comma-separated allow-list. An
allowed origin gets credentialed CORS headers. ``*`` allows any origin but
never with credentials. Every other origin gets no ``Access-Control-*``
header at all: its preflight is refused, and headers an inner app adds (the
legacy app echoes any origin) are stripped from the response.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

__all__ = ["CorsGuard", "cors_origins_from_env"]

_METHODS = "GET, POST, PUT, PATCH, DELETE, OPTIONS"


def cors_origins_from_env() -> list[str]:
    raw = os.environ.get("PROTONEO_CORS_ORIGINS", "")
    return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]


class CorsGuard:
    def __init__(self, app: ASGIApp, *, origins: Sequence[str] = ()) -> None:
        self.app = app
        self.wildcard = "*" in origins
        self.origins = frozenset(o for o in origins if o != "*")

    def _allow(self, origin: str) -> dict[str, str]:
        if origin in self.origins:
            return {
                "access-control-allow-origin": origin,
                "access-control-allow-credentials": "true",
                "vary": "Origin",
            }
        if self.wildcard:
            return {"access-control-allow-origin": "*"}
        return {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin is None:
            await self.app(scope, receive, send)
            return
        allow = self._allow(origin)
        preflight = scope["method"] == "OPTIONS" and "access-control-request-method" in headers
        if preflight:
            await self._preflight(allow, headers)(scope, receive, send)
            return

        async def send_filtered(message: Message) -> None:
            if message["type"] == "http.response.start":
                out = MutableHeaders(scope=message)
                for key in {k for k in out.keys() if k.startswith("access-control-")}:
                    del out[key]
                for key, value in allow.items():
                    out[key] = value
            await send(message)

        await self.app(scope, receive, send_filtered)

    def _preflight(self, allow: dict[str, str], headers: Headers) -> Response:
        if not allow:
            return Response("CORS origin not allowed", status_code=403, media_type="text/plain")
        requested = headers.get("access-control-request-headers", "")
        extra = {"access-control-allow-methods": _METHODS, "access-control-max-age": "600"}
        if requested:
            extra["access-control-allow-headers"] = requested
        return Response(status_code=204, headers=allow | extra)
