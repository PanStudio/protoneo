"""Kernel test fixtures. ``codex`` holds fakes for the ChatGPT subscription tests."""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from protoneo.llm.auth_store import AuthStore, Credentials
from protoneo.llm.codex_oauth import AUTH_CLAIM, CODEX_PROVIDER

Handler = Callable[[httpx.Request], httpx.Response]


def jwt(payload: dict[str, Any]) -> str:
    def part(data: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    return f"{part({'alg': 'none'})}.{part(payload)}.sig"


def access_token(account: str = "acct-1", plan: str = "pro", n: int = 0) -> str:
    return jwt({AUTH_CLAIM: {"chatgpt_account_id": account, "chatgpt_plan_type": plan}, "n": n})


def token_response(n: int = 0, expires_in: int = 3600) -> dict[str, Any]:
    return {
        "access_token": access_token(n=n), "refresh_token": f"refresh-{n}",
        "id_token": jwt({"email": "me@example.org"}), "expires_in": expires_in,
    }  # fmt: skip


def logged_in(home: Path, *, expires_in: float = 3600, n: int = 0) -> AuthStore:
    store = AuthStore(home)
    store.save(Credentials(
        provider=CODEX_PROVIDER, access=access_token(n=n), refresh=f"refresh-{n}",
        expires_at=time.time() + expires_in, account_id="acct-1", email="me@example.org",
        plan="pro",
    ))  # fmt: skip
    return store


def sse(*events: dict[str, Any]) -> httpx.Response:
    body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
    return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})


def completed(model: str, *, output_tokens: int = 7) -> dict[str, Any]:
    usage = {
        "input_tokens": 11, "output_tokens": output_tokens, "total_tokens": 11 + output_tokens,
        "output_tokens_details": {"reasoning_tokens": 3},
    }  # fmt: skip
    return {"type": "response.completed",
            "response": {"model": model, "status": "completed", "usage": usage}}  # fmt: skip


def text_events(model: str, text: str) -> list[dict[str, Any]]:
    half = len(text) // 2
    item = {"type": "message", "role": "assistant",
            "content": [{"type": "output_text", "text": text}]}  # fmt: skip
    return [
        {"type": "response.created", "response": {"model": model}},
        {"type": "response.output_text.delta", "delta": text[:half]},
        {"type": "response.output_text.delta", "delta": text[half:]},
        {"type": "response.output_item.done", "item": item},
        completed(model),
    ]


def tool_events(model: str, name: str, arguments: dict[str, Any]) -> list[dict[str, Any]]:
    item = {"type": "function_call", "id": "fc_1", "call_id": "call_9", "name": name,
            "arguments": json.dumps(arguments)}  # fmt: skip
    return [
        {"type": "response.created", "response": {"model": model}},
        {"type": "response.output_item.done", "item": item},
        completed(model),
    ]


class CodexFakes:
    jwt = staticmethod(jwt)
    access_token = staticmethod(access_token)
    token_response = staticmethod(token_response)
    logged_in = staticmethod(logged_in)
    sse = staticmethod(sse)
    completed = staticmethod(completed)
    text_events = staticmethod(text_events)
    tool_events = staticmethod(tool_events)


@pytest.fixture
def codex() -> type[CodexFakes]:
    return CodexFakes
