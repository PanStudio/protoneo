"""Provider routes: endpoint and subscription status, subscription login and logout.

The ChatGPT subscription (``openai_codex``) logs in through a PKCE flow the
UI drives. ``POST /providers/login`` returns the authorize URL and the flow
mode. In ``callback`` mode the server's one-shot listener on
127.0.0.1:1455 completes the flow when the browser lands there; in ``paste``
mode the user pastes the redirect URL into ``POST /providers/{name}/callback``.
The UI polls ``GET /providers/{name}/login-status`` in either mode. Tokens
never leave the server; responses carry only ``AuthStatus``. The Claude and
Copilot routes use the machine's own CLI logins, so they report status and the
command to run, and offer no login flow here.
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from protoneo.api.v1.settings import mask_secrets
from protoneo.core.errors import NotFound
from protoneo.llm import settings as llm_settings
from protoneo.llm.auth_store import AuthStatus
from protoneo.llm.codex_login import FlowMode, FlowState, LoginFlow
from protoneo.llm.codex_oauth import CODEX_PROVIDER
from protoneo.llm.providers.registry import ProviderRegistry
from protoneo.runtime.context import KernelContext

__all__ = ["providers_of", "providers_router"]


class LoginRequest(BaseModel):
    provider: str = Field(min_length=1)


class LoginStart(BaseModel):
    flow_id: str
    provider: str
    authorize_url: str
    mode: FlowMode


class CallbackRequest(BaseModel):
    flow_id: str = Field(min_length=1)
    code_or_url: str = Field(min_length=1)


class LoginStatus(BaseModel):
    flow_id: str
    provider: str
    state: FlowState
    error: str | None = None
    status: AuthStatus


class LogoutResult(BaseModel):
    provider: str
    logged_in: bool


def _login_status(ctx: KernelContext, flow: LoginFlow) -> LoginStatus:
    return LoginStatus(
        flow_id=flow.flow_id, provider=flow.provider, state=flow.state, error=flow.error,
        status=ctx.subscriptions.status(),
    )  # fmt: skip


def _external_status(status: AuthStatus, login_command: str, route_prefix: str) -> dict[str, Any]:
    return status.model_dump() | {
        "oauth_enabled": False, "login_command": login_command, "route_prefix": route_prefix,
    }  # fmt: skip


async def providers_of(
    ctx: KernelContext, registry: ProviderRegistry, *, fresh: bool = False
) -> dict[str, Any]:
    """The body of ``GET /providers``."""
    settings = llm_settings.load_settings()
    endpoints = [e.model_dump() for e in llm_settings.all_configured_endpoints(settings)]
    codex = ctx.subscriptions.status().model_dump() | {"oauth_enabled": True}
    sdks = (ctx.claude_sdk, ctx.copilot_sdk)
    statuses = await asyncio.gather(*(sdk.status(fresh=fresh) for sdk in sdks))
    external = [
        _external_status(status, sdk.login_command, sdk.prefix)
        for sdk, status in zip(sdks, statuses, strict=True)
    ]
    body = {"endpoints": endpoints, "subscriptions": [codex, *external, *registry.all_status()]}
    masked: dict[str, Any] = mask_secrets(body)
    return masked


def providers_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["providers"])
    registry = ProviderRegistry()  # type: ignore[no-untyped-call]  # legacy module

    @router.get("/providers")
    async def list_providers(fresh: bool = False) -> dict[str, Any]:
        """Configured endpoints and subscription providers with their login status.

        The Claude and Copilot logins come from their CLIs, which take a second
        or two to ask. A read answers with the last answer and refreshes it in
        the background once it is old; ``fresh=true`` asks the CLIs again and
        waits, for an explicit re-check after signing in or out.
        """
        return await providers_of(ctx, registry, fresh=fresh)

    @router.post("/providers/login")
    async def start_login(body: LoginRequest) -> LoginStart:
        """Start a subscription login; open ``authorize_url`` in a browser."""
        flow = await ctx.logins.start(body.provider)
        return LoginStart(
            flow_id=flow.flow_id, provider=flow.provider, authorize_url=flow.authorize_url,
            mode=flow.mode,
        )  # fmt: skip

    @router.post("/providers/{name}/callback")
    async def complete_login(name: str, body: CallbackRequest) -> LoginStatus:
        """Finish a login with the pasted redirect URL or authorization code."""
        flow = await ctx.logins.complete(name, body.flow_id, body.code_or_url)
        return _login_status(ctx, flow)

    @router.get("/providers/{name}/login-status")
    async def login_status(
        name: str, flow_id: Annotated[str, Query(min_length=1)]
    ) -> LoginStatus:
        return _login_status(ctx, ctx.logins.get(name, flow_id))

    @router.post("/providers/{name}/logout")
    async def logout(name: str) -> LogoutResult:
        """Delete the stored credentials of a subscription provider."""
        if name == CODEX_PROVIDER:
            ctx.subscriptions.logout()
            return LogoutResult(provider=name, logged_in=False)
        if name not in registry.list_providers():
            known = [CODEX_PROVIDER, *registry.list_providers()]
            raise NotFound(f"unknown provider {name!r}", providers=known)
        registry.logout(name)
        return LogoutResult(provider=name, logged_in=False)

    return router
