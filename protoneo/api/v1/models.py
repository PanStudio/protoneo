"""Model and provider routes over the ``protoneo.llm`` services (architecture §13, §16).

``GET /models`` joins the settings model catalog with the kernel lineup's
roles. ``POST /models/discover`` probes the configured endpoints and updates
the discovery cache. Provider status and logout use one ``ProviderRegistry``
built with the router. Credentials are never returned.
"""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter

from protoneo.api.v1.settings import mask_secrets
from protoneo.core.errors import NotFound
from protoneo.llm import settings as llm_settings
from protoneo.llm.discovery import discover_all
from protoneo.llm.model_catalog import build_model_catalog, cache_from_discovery_results
from protoneo.llm.providers.registry import ProviderRegistry
from protoneo.runtime.context import KernelContext

__all__ = ["models_router"]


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
        """The settings model catalog and the kernel lineup's role bindings."""
        settings = llm_settings.load_settings()
        body = {
            "catalog": build_model_catalog(settings),
            "active_models": settings.active_models,
            "lineup": _lineup(ctx),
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

    @router.get("/providers")
    async def list_providers() -> dict[str, Any]:
        """Configured endpoints and subscription providers with their login status."""
        settings = llm_settings.load_settings()
        endpoints = [e.model_dump() for e in llm_settings.all_configured_endpoints(settings)]
        body = {"endpoints": endpoints, "subscriptions": registry.all_status()}
        masked: dict[str, Any] = mask_secrets(body)
        return masked

    @router.post("/providers/{name}/logout")
    async def logout(name: str) -> dict[str, Any]:
        if name not in registry.list_providers():
            raise NotFound(f"unknown provider {name!r}", providers=registry.list_providers())
        registry.logout(name)
        return {"provider": name, "logged_in": False}

    return router
