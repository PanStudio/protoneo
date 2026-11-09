"""Model and provider routes over the ``protoneo.llm`` services (architecture §13, §16).

``GET /models`` joins the settings model catalog with the kernel lineup's
roles and lists the ChatGPT subscription models as ``codex/<model>`` routes.
``POST /models/discover`` probes the configured endpoints and updates the
discovery cache. Credentials are never returned.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from protoneo.api.v1.settings import mask_secrets
from protoneo.llm import settings as llm_settings
from protoneo.llm.codex_oauth import CODEX_PROVIDER
from protoneo.llm.discovery import discover_all
from protoneo.llm.gateway_claude_sdk import ClaudeSdkGateway
from protoneo.llm.gateway_codex import CODEX_PREFIX
from protoneo.llm.gateway_copilot_sdk import CopilotSdkGateway
from protoneo.llm.model_catalog import build_model_catalog, cache_from_discovery_results
from protoneo.llm.providers.registry import ProviderRegistry
from protoneo.runtime.context import KernelContext

__all__ = ["SubscriptionModel", "models_router", "subscription_models"]


class SubscriptionModel(BaseModel):
    """A model route served through a subscription login. Always ``cloud``."""

    route: str
    display_name: str
    provider: str
    context_window: int
    locality: str = "cloud"
    reasoning_efforts: list[str] = []
    requires_login: bool = True
    logged_in: bool


async def _sdk_models(gateway: ClaudeSdkGateway | CopilotSdkGateway) -> list[SubscriptionModel]:
    """The models a CLI login can serve, or none when that login is absent."""
    if not (await gateway.status()).logged_in:
        return []
    out: list[SubscriptionModel] = []
    for entry in await gateway.models():
        route = gateway.prefix + str(entry["id"])
        info = gateway.capabilities(route)
        out.append(SubscriptionModel(
            route=route, display_name=info.display_name, provider=gateway.provider,
            context_window=info.context_window, locality=info.locality,
            reasoning_efforts=list(entry.get("supported_reasoning_efforts") or []),
            logged_in=True,
        ))  # fmt: skip
    return out


async def subscription_models(ctx: KernelContext) -> list[SubscriptionModel]:
    logged_in = ctx.subscriptions.logged_in()
    out: list[SubscriptionModel] = []
    for entry in ctx.codex.models():
        route = CODEX_PREFIX + str(entry["id"])
        info = ctx.codex.capabilities(route)
        out.append(SubscriptionModel(
            route=route, display_name=info.display_name, provider=CODEX_PROVIDER,
            context_window=info.context_window, locality=info.locality,
            reasoning_efforts=list(entry.get("supported_reasoning_efforts") or []),
            logged_in=logged_in,
        ))  # fmt: skip
    for found in await asyncio.gather(_sdk_models(ctx.claude_sdk), _sdk_models(ctx.copilot_sdk)):
        out.extend(found)
    return out


def _lineup(ctx: KernelContext) -> dict[str, Any] | None:
    if ctx.lineup is None:
        return None
    roles = {}
    for role in ctx.lineup.roles():
        b = ctx.lineup.resolve(role)
        roles[role] = {
            "model_key": b.model_key, "route": b.route, "node": b.node, "family": b.family,
            "context_window": b.context_window, "thinking": b.thinking,
        }  # fmt: skip
    return {"name": ctx.lineup.name, "roles": roles}


def _credentials(registry: ProviderRegistry) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for name in registry.list_providers():
        info = registry.resolve_credential_info(name)
        if info.get("api_key"):
            found[name] = info
    key = os.getenv("OPENROUTER_API_KEY")
    if key:
        found["openrouter"] = {
            "provider": "openrouter", "api_key": key, "api_key_source": "env",
            "token_type": "api_key",
        }  # fmt: skip
    return found


async def _discover(registry: ProviderRegistry) -> dict[str, Any]:
    settings = llm_settings.load_settings()
    credentials = _credentials(registry)
    for name in ("openrouter", "openai"):
        if credentials.get(name):
            settings.provider_enabled.setdefault(name, True)
    results = await discover_all(
        localhost_endpoints=[e.model_dump() for e in settings.localhost_endpoints],
        lan_endpoints=[e.model_dump() for e in settings.lan_endpoints],
        provider_credentials=credentials,
        openrouter_free_only=settings.openrouter_free_only,
        cached_models=settings.discovered_models,
        force_refresh=True,
    )
    cached, _ = cache_from_discovery_results(results, settings.discovered_models)
    settings.discovered_models = {**settings.discovered_models, **cached}
    llm_settings.save_settings(settings)
    return results


def models_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["models"])
    registry = ProviderRegistry()  # type: ignore[no-untyped-call]  # legacy module

    @router.get("/models")
    async def list_models() -> dict[str, Any]:
        """The settings catalog, the lineup's role bindings and the subscription models."""
        settings = llm_settings.load_settings()
        body = {
            "catalog": build_model_catalog(settings),
            "active_models": settings.active_models,
            "lineup": _lineup(ctx),
            "subscription_models": [m.model_dump() for m in await subscription_models(ctx)],
        }
        masked: dict[str, Any] = mask_secrets(body)
        return masked

    @router.post("/models/discover")
    async def discover_models() -> dict[str, Any]:
        """Probe the configured endpoints and providers, and refresh the discovery cache."""
        results = await _discover(registry)
        body = {"results": results, "catalog": build_model_catalog(llm_settings.load_settings())}
        masked: dict[str, Any] = mask_secrets(body)
        return masked

    return router
