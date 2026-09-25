"""Subscription credentials: file modes, proactive locked refresh, and the login flows."""

from __future__ import annotations

import asyncio
import json
import stat
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from protoneo.core.errors import LoginFailed
from protoneo.llm.auth_store import AuthStore
from protoneo.llm.codex_login import LoginFlows
from protoneo.llm.codex_oauth import CODEX_PROVIDER, CodexAuth, parse_code_input

# Starting a flow tries to bind the callback listener; pytest-socket refuses, so paste mode.
NO_LISTENER = pytest.mark.filterwarnings("ignore:A test tried to use socket")


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


async def test_exchange_stores_tokens_privately_and_status_hides_them(
    tmp_path: Path, codex: Any
) -> None:
    forms: list[dict[str, list[str]]] = []

    def tokens(request: httpx.Request) -> httpx.Response:
        forms.append(parse_qs(request.content.decode()))
        return httpx.Response(200, json=codex.token_response())

    auth = CodexAuth(AuthStore(tmp_path), transport=httpx.MockTransport(tokens))
    creds = await auth.exchange("the-code", "the-verifier")
    assert creds.account_id == "acct-1" and creds.email == "me@example.org"
    assert forms[0]["grant_type"] == ["authorization_code"]
    assert forms[0]["code_verifier"] == ["the-verifier"]
    path = tmp_path / "auth" / f"{CODEX_PROVIDER}.json"
    assert _mode(path) == 0o600 and _mode(path.parent) == 0o700
    status = auth.status()
    assert status.logged_in and status.plan == "pro" and status.account_email == "me@example.org"
    assert "refresh" not in json.dumps(status.model_dump())
    assert auth.logout() and not auth.status().logged_in


async def test_concurrent_callers_share_one_proactive_refresh(tmp_path: Path, codex: Any) -> None:
    codex.logged_in(tmp_path, expires_in=60)
    refreshes = 0

    async def tokens(request: httpx.Request) -> httpx.Response:
        nonlocal refreshes
        refreshes += 1
        await asyncio.sleep(0.01)
        return httpx.Response(200, json=codex.token_response(n=refreshes))

    auth = CodexAuth(AuthStore(tmp_path), transport=httpx.MockTransport(tokens))
    got = await asyncio.gather(*(auth.credentials() for _ in range(5)))
    assert refreshes == 1 and len({c.access for c in got}) == 1
    assert got[0].refresh == "refresh-1"


def test_parse_code_input_accepts_url_fragment_and_code() -> None:
    url = "http://localhost:1455/auth/callback?code=abc&state=xyz"
    assert parse_code_input(url) == ("abc", "xyz")
    assert parse_code_input("abc#xyz") == ("abc", "xyz")
    assert parse_code_input("code=abc&state=xyz") == ("abc", "xyz")
    assert parse_code_input(" abc ") == ("abc", None)
    with pytest.raises(LoginFailed):
        parse_code_input("http://localhost:1455/auth/callback?error=access_denied")


@NO_LISTENER
async def test_paste_flow_checks_state_then_completes(tmp_path: Path, codex: Any) -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=codex.token_response()))
    flows = LoginFlows(CodexAuth(AuthStore(tmp_path), transport=transport))
    flow = await flows.start(CODEX_PROVIDER)
    assert flow.mode == "paste"  # the unit suite cannot bind sockets
    state = parse_qs(urlparse(flow.authorize_url).query)["state"][0]
    with pytest.raises(LoginFailed):
        await flows.complete(CODEX_PROVIDER, flow.flow_id, "abc#wrong-state")
    retry = await flows.start(CODEX_PROVIDER)
    done = await flows.complete(CODEX_PROVIDER, retry.flow_id, f"abc#{_state(retry)}")
    assert done.state == "complete" and flows.auth.logged_in()
    assert state != _state(retry)
    await flows.close()


@NO_LISTENER
async def test_callback_listener_completes_the_flow(tmp_path: Path, codex: Any) -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=codex.token_response()))
    flows = LoginFlows(CodexAuth(AuthStore(tmp_path), transport=transport))
    flow = await flows.start(CODEX_PROVIDER)
    flows._listening_for = flow.flow_id  # what a bound listener records
    status, _ = await flows.handle_callback("/elsewhere")
    assert status.startswith("404")
    status, message = await flows.handle_callback(
        f"/auth/callback?code=abc&state={_state(flow)}"
    )
    assert status.startswith("200") and "complete" in message
    assert flows.get(CODEX_PROVIDER, flow.flow_id).state == "complete"
    await flows.close()


def _state(flow: Any) -> str:
    return parse_qs(urlparse(flow.authorize_url).query)["state"][0]
