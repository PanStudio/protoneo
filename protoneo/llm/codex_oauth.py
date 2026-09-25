"""ChatGPT subscription OAuth for the Codex backend (provider ``openai_codex``).

The flow is the Codex CLI's public PKCE client: an authorize URL whose
redirect lands on ``http://localhost:1455/auth/callback``, then a
form-encoded code exchange at the token URL. The access token is a JWT whose
``https://api.openai.com/auth`` claim holds the ChatGPT account id that every
backend request must send.

``CodexAuth`` hands out a valid access token. It refreshes before expiry
under an asyncio lock, so concurrent turns trigger one refresh and never
race to overwrite each other's tokens.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import secrets
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from protoneo.core.errors import LoginFailed, LoginRequired
from protoneo.llm.auth_store import AuthStatus, AuthStore, Credentials, jwt_claims
from protoneo.llm.errors import sanitize_error_message

__all__ = [
    "CODEX_PROVIDER",
    "CodexAuth",
    "Pkce",
    "authorize_url",
    "credentials_from_tokens",
    "new_pkce",
    "parse_code_input",
]

CODEX_PROVIDER = "openai_codex"
DISPLAY_NAME = "ChatGPT subscription (Codex)"
CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
AUTHORIZE_URL = "https://auth.openai.com/oauth/authorize"
TOKEN_URL = "https://auth.openai.com/oauth/token"
REDIRECT_URI = "http://localhost:1455/auth/callback"
SCOPE = "openid profile email offline_access"
ORIGINATOR = "protoneo"
AUTH_CLAIM = "https://api.openai.com/auth"
PROFILE_CLAIM = "https://api.openai.com/profile"
REFRESH_MARGIN_S = 300.0
TOKEN_TIMEOUT_S = 30.0


@dataclass(frozen=True)
class Pkce:
    verifier: str
    challenge: str
    state: str


def new_pkce() -> Pkce:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return Pkce(verifier=verifier, challenge=challenge, state=secrets.token_hex(16))


def authorize_url(pkce: Pkce) -> str:
    params = {
        "response_type": "code", "client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI,
        "scope": SCOPE, "code_challenge": pkce.challenge, "code_challenge_method": "S256",
        "state": pkce.state, "id_token_add_organizations": "true",
        "codex_cli_simplified_flow": "true", "originator": ORIGINATOR,
    }  # fmt: skip
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def parse_code_input(raw: str) -> tuple[str, str | None]:
    """``(code, state)`` from a pasted redirect URL, ``code#state``, a query string or a code."""
    value = raw.strip()
    if not value:
        raise LoginFailed("paste the redirect URL or the authorization code")
    parsed = urlparse(value)
    query = parse_qs(parsed.query) if parsed.scheme and parsed.query else None
    if query is None and "code=" in value:
        query = parse_qs(value.lstrip("?"))
    if query is not None:
        code = (query.get("code") or [""])[0]
        if not code:
            raise LoginFailed("the pasted URL carries no authorization code")
        states = query.get("state")
        return code, states[0] if states else None
    if "#" in value:
        code, state = value.split("#", 1)
        return code, state or None
    return value, None


def credentials_from_tokens(
    data: dict[str, Any], *, previous: Credentials | None = None
) -> Credentials:
    """Credentials from a token endpoint response. The account id must be in the JWT."""
    access, refresh = data.get("access_token"), data.get("refresh_token")
    expires_in = data.get("expires_in")
    if not isinstance(access, str) or not isinstance(expires_in, (int, float)):
        raise LoginFailed("the token response is missing access_token or expires_in")
    if not isinstance(refresh, str) or not refresh:
        if previous is None:
            raise LoginFailed("the token response is missing refresh_token")
        refresh = previous.refresh
    claims = jwt_claims(access)
    auth = claims.get(AUTH_CLAIM) if isinstance(claims.get(AUTH_CLAIM), dict) else {}
    account = auth.get("chatgpt_account_id") if isinstance(auth, dict) else None
    if not isinstance(account, str) or not account:
        raise LoginFailed("the access token carries no ChatGPT account id")
    id_claims = jwt_claims(data["id_token"]) if isinstance(data.get("id_token"), str) else {}
    profile = claims.get(PROFILE_CLAIM) if isinstance(claims.get(PROFILE_CLAIM), dict) else {}
    email = id_claims.get("email") or (profile or {}).get("email")
    plan = auth.get("chatgpt_plan_type") if isinstance(auth, dict) else None
    return Credentials(
        provider=CODEX_PROVIDER, access=access, refresh=refresh,
        expires_at=time.time() + float(expires_in), account_id=account,
        email=email if isinstance(email, str) else (previous.email if previous else None),
        plan=plan if isinstance(plan, str) else (previous.plan if previous else None),
    )  # fmt: skip


class CodexAuth:
    """Login state and token refresh for ``openai_codex``. Construct once per kernel."""

    provider = CODEX_PROVIDER
    display_name = DISPLAY_NAME

    def __init__(
        self, store: AuthStore, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.store = store
        self.transport = transport
        self._lock = asyncio.Lock()

    def status(self) -> AuthStatus:
        return self.store.status(CODEX_PROVIDER, DISPLAY_NAME)

    def logged_in(self) -> bool:
        return self.store.load(CODEX_PROVIDER) is not None

    def logout(self) -> bool:
        return self.store.delete(CODEX_PROVIDER)

    async def exchange(self, code: str, verifier: str) -> Credentials:
        """Trade an authorization code for tokens and store them."""
        form = {
            "grant_type": "authorization_code", "client_id": CLIENT_ID, "code": code,
            "code_verifier": verifier, "redirect_uri": REDIRECT_URI,
        }  # fmt: skip
        creds = credentials_from_tokens(await self._token_request(form, "exchange"))
        self.store.save(creds)
        return creds

    async def credentials(self, *, force_refresh: bool = False) -> Credentials:
        """Valid credentials, refreshed when they expire within the margin."""
        async with self._lock:
            creds = self.store.load(CODEX_PROVIDER)
            if creds is None:
                raise LoginRequired(
                    "log in with your ChatGPT subscription to use codex/ models",
                    provider=CODEX_PROVIDER,
                )
            if force_refresh or creds.expires_within(REFRESH_MARGIN_S):
                creds = await self._refresh(creds)
            return creds

    async def _refresh(self, creds: Credentials) -> Credentials:
        form = {
            "grant_type": "refresh_token", "refresh_token": creds.refresh, "client_id": CLIENT_ID,
        }  # fmt: skip
        try:
            data = await self._token_request(form, "refresh")
        except LoginFailed as exc:
            raise LoginRequired(
                f"the ChatGPT login could not be refreshed; log in again ({exc.detail})",
                provider=CODEX_PROVIDER,
            ) from exc
        fresh = credentials_from_tokens(data, previous=creds)
        self.store.save(fresh)
        return fresh

    async def _token_request(self, form: dict[str, str], operation: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=TOKEN_TIMEOUT_S, transport=self.transport) as client:
            try:
                response = await client.post(TOKEN_URL, data=form)
            except httpx.HTTPError as exc:
                reason = sanitize_error_message(exc)
                raise LoginFailed(f"token {operation} failed: {reason}") from exc
        if response.status_code != 200:
            text = sanitize_error_message(response.text[:300])
            raise LoginFailed(f"token {operation} failed ({response.status_code}): {text}")
        body = response.json()
        if not isinstance(body, dict):
            raise LoginFailed(f"token {operation} returned no JSON object")
        return body
