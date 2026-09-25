"""AppManifest v2: how an application plugs into the kernel (architecture §15.3).

An app hands the kernel a manifest. The kernel applies the app's migrations,
builds its policies and tools from the manifest factories with the one
``KernelContext``, registers its protocols, and mounts its router under
``/api/v1/apps/{name}``. Only fields the kernel reads are declared here
(rule 15); casting joins when its registry exists. ``report_templates`` is a
hook rather than a list because an app's templates can depend on the run (its
program, the lineup's writer); the report routes call it per run.
``exporters`` build the export formats the app adds beside the kernel JSON.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from protoneo.core.errors import Conflict, ValidationFailed
from protoneo.core.spec import RunSpec
from protoneo.policy.base import Policy
from protoneo.probes.report_types import ReportTemplate
from protoneo.protocols.base import Protocol
from protoneo.runtime.export import Exporter
from protoneo.tools.base import Tool

if TYPE_CHECKING:
    from fastapi import APIRouter

    from protoneo.runtime.context import KernelContext

__all__ = ["AppManifest", "UIPlugin", "migrate_app", "register_app"]

APP_NAME = re.compile(r"^[a-z][a-z0-9_]*$")


@dataclass(frozen=True)
class UIPlugin:
    route_prefix: str  # e.g. "/decision"
    nav_label: str
    icon: str  # a name from the kernel icon set


@dataclass
class AppManifest:
    name: str  # [a-z][a-z0-9_]*
    display_name: str
    version: str
    description: str
    policies: dict[str, Callable[[KernelContext], Policy]] = field(default_factory=dict)
    protocols: dict[str, type[Protocol]] = field(default_factory=dict)
    tools: list[Callable[[KernelContext], Tool]] = field(default_factory=list)
    exporters: list[Callable[[KernelContext], Exporter]] = field(default_factory=list)
    report_templates: Callable[[KernelContext, RunSpec], list[ReportTemplate]] | None = None
    migrations_dir: Path | None = None
    router: Callable[[KernelContext], APIRouter] | None = None
    ui: UIPlugin | None = None
    on_startup: Callable[[KernelContext], Awaitable[None]] | None = None
    on_shutdown: Callable[[KernelContext], Awaitable[None]] | None = None


async def migrate_app(ctx: KernelContext, manifest: AppManifest) -> list[int]:
    """Apply the app's pending migrations. Safe to repeat."""
    if manifest.migrations_dir is None:
        return []
    return await ctx.store.apply_app_migrations(manifest.name, manifest.migrations_dir)


def register_app(ctx: KernelContext, manifest: AppManifest) -> None:
    """Add the app's policies, protocols and tools to the context registries.

    Registering the same manifest object twice is a no-op; a second app with
    the same name, or a policy name another app already owns, is a ``Conflict``.
    """
    if not APP_NAME.match(manifest.name):
        raise ValidationFailed(f"app name {manifest.name!r} must match {APP_NAME.pattern}")
    existing = ctx.apps.get(manifest.name)
    if existing is manifest:
        return
    if existing is not None:
        raise Conflict(f"app {manifest.name!r} is already registered")
    taken = sorted(set(manifest.policies) & set(ctx.policies))
    if taken:
        raise Conflict(f"app {manifest.name!r} redefines policies {taken}")
    for key, cls in manifest.protocols.items():
        if key != cls.name:
            raise ValidationFailed(f"protocol key {key!r} differs from {cls.name!r}")
        ctx.protocols.register(cls)
    for factory in manifest.tools:
        ctx.tools.register(_bind(factory, ctx))
    for name, make in manifest.policies.items():
        ctx.policies[name] = make(ctx)
    ctx.apps[manifest.name] = manifest


def _bind(factory: Callable[[KernelContext], Tool], ctx: KernelContext) -> Callable[[], Tool]:
    return lambda: factory(ctx)
