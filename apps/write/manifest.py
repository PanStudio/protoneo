"""ProtoNeo Write app registration and lifecycle."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter

from apps.write.api import write_router
from apps.write.service import WriteService
from protoneo.sdk import AppManifest, KernelContext, UIPlugin

MIGRATIONS = Path(__file__).resolve().parent / "migrations"


class WriteApp:
    def service(self, ctx: KernelContext) -> WriteService:
        service = ctx.app_state.get("write")
        if not isinstance(service, WriteService):
            service = ctx.app_state["write"] = WriteService(ctx)
        return service

    def router(self, ctx: KernelContext) -> APIRouter:
        return write_router(ctx, self.service(ctx))

    async def startup(self, ctx: KernelContext) -> None:
        await self.service(ctx).startup()

    async def shutdown(self, ctx: KernelContext) -> None:
        service = ctx.app_state.pop("write", None)
        if isinstance(service, WriteService):
            await service.close()

    def manifest(self) -> AppManifest:
        return AppManifest(
            name="write", display_name="ProtoNeo Write", version="0.1.0",
            description="Local manuscript revision from Review findings and author tasks.",
            migrations_dir=MIGRATIONS, router=self.router,
            ui=UIPlugin(route_prefix="/write", nav_label="Write", icon="document"),
            on_startup=self.startup, on_shutdown=self.shutdown,
        )


manifest = WriteApp().manifest()
