"""v2 manifests: mounted under /api/v1/apps/{name}, listed, wired into the context."""

from __future__ import annotations

from collections.abc import Callable

import httpx
from fastapi import FastAPI

from protoneo.api.factory import create_app
from protoneo.runtime.context import KernelContext
from protoneo.runtime.manifest import AppManifest


async def test_v2_app_is_listed_mounted_and_wired(
    ctx: KernelContext, app: FastAPI, client: httpx.AsyncClient, hooks: list[str]
) -> None:
    auth = {"Authorization": f"Bearer {app.state.token}"}
    listed = (await client.get("/api/v1/apps", headers=auth)).json()
    assert listed["next_cursor"] is None
    assert listed["items"] == [
        {
            "name": "probe", "display_name": "Probe", "version": "0.1.0",
            "description": "Test app",
            "ui": {"route_prefix": "/probe", "nav_label": "Probe", "icon": "flask"},
        }
    ]  # fmt: skip
    assert (await client.get("/api/v1/apps/probe/ping", headers=auth)).json() == {"ok": True}
    # Manifest policies land in the registry the RunService reads.
    assert set(ctx.runs.policies) == {"generic", "probe_generic"}
    assert hooks == ["startup"]


async def test_kernel_errors_render_as_problem_json(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    auth = {"Authorization": f"Bearer {app.state.token}"}
    response = await client.get("/api/v1/apps/probe/missing", headers=auth)
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body["type"] == "urn:protoneo:error:not-found"
    assert body["detail"] == "nothing here"
    assert body["instance"] == "/api/v1/apps/probe/missing"


async def test_lifespan_runs_hooks_and_recovers_runs(
    ctx: KernelContext, make_probe: Callable[[list[str]], AppManifest]
) -> None:
    calls: list[str] = []

    async def recover() -> list[str]:
        calls.append("recover")
        return []

    ctx.runs.recover = recover  # type: ignore[method-assign]
    application = create_app(ctx, [make_probe(calls)], legacy=False, cors_origins=[])
    async with application.router.lifespan_context(application):
        assert calls == ["startup", "recover"]
    assert calls == ["startup", "recover", "shutdown"]
