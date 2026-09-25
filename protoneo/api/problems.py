"""RFC 9457 problem+json responses for the kernel API (architecture §16).

Kernel errors carry their own stable ``type`` URI, title and status
(``protoneo.core.errors``). Request validation and plain HTTP errors get
fixed URIs here, so every error body the API returns has the same shape.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from protoneo.core.errors import ProtoNeoError

__all__ = ["PROBLEM_JSON", "REQUEST_INVALID", "install_problem_handlers", "problem"]

PROBLEM_JSON = "application/problem+json"
REQUEST_INVALID = "urn:protoneo:error:request-invalid"
_HTTP = "urn:protoneo:error:http-"


def problem(
    status: int, type_uri: str, detail: str, *, instance: str | None = None, **extra: Any
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": type_uri,
        "title": HTTPStatus(status).phrase,
        "status": status,
        "detail": detail,
    }
    if instance is not None:
        body["instance"] = instance
    body.update(extra)
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON)


async def _kernel_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ProtoNeoError)
    body = exc.to_problem(instance=request.url.path)
    return JSONResponse(body, status_code=exc.status, media_type=PROBLEM_JSON)


async def _request_invalid(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors = [
        f"{'.'.join(map(str, e.get('loc', ()))) or '<root>'}: {e.get('msg', '')}"
        for e in exc.errors()
    ]
    return problem(
        422, REQUEST_INVALID, "; ".join(errors), instance=request.url.path, errors=errors
    )


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    response = problem(
        exc.status_code, f"{_HTTP}{exc.status_code}", str(exc.detail), instance=request.url.path
    )
    for key, value in (exc.headers or {}).items():
        response.headers[key] = value
    return response


def install_problem_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ProtoNeoError, _kernel_error)
    app.add_exception_handler(RequestValidationError, _request_invalid)
    app.add_exception_handler(StarletteHTTPException, _http_error)
