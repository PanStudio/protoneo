"""KernelContext: the one construction point for kernel services (architecture §15.2).

``open_kernel`` opens the store, loads the lineup, builds and checks the LLM
gateway, and wires the services. The CLI and the API server each build one
context and pass it down; nothing reads a module global (rule 3). Tests
inject ``llm`` (a ``ScriptedLLM``) and ``parse_fn`` so no network or worker
process is involved.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from protoneo.core.errors import ValidationFailed
from protoneo.core.spec import Span
from protoneo.llm.gateway import LLMGateway
from protoneo.llm.gateway_litellm import LiteLLMGateway
from protoneo.llm.lineup import Lineup
from protoneo.policy.base import Policy
from protoneo.policy.generic import GenericPolicy
from protoneo.probes.interview import InterviewProbe
from protoneo.probes.report import ReportBuilder
from protoneo.protocols.registry import ProtocolRegistry, default_registry
from protoneo.runtime.events import EventService
from protoneo.runtime.manifest import AppManifest, migrate_app, register_app
from protoneo.runtime.service import RunService
from protoneo.runtime.tokens import TokenHub
from protoneo.sources.service import ParseFn, SourceService
from protoneo.store import Store
from protoneo.store.paths import db_path as default_db_path
from protoneo.store.paths import protoneo_home
from protoneo.tools.registry import ToolRegistry, default_tool_registry

__all__ = ["KernelContext", "build_context", "open_kernel"]


@dataclass(frozen=True)
class KernelContext:
    home: Path
    store: Store
    sources: SourceService
    runs: RunService
    llm: LLMGateway
    lineup: Lineup | None
    tools: ToolRegistry
    protocols: ProtocolRegistry
    events: EventService
    tokens: TokenHub
    reports: ReportBuilder
    interviews: InterviewProbe
    # Kernel-owned registries filled while apps register. ``policies`` is the
    # same dict the RunService reads, so policies built from manifest
    # factories (which need this context) reach runs without a module global.
    policies: dict[str, Policy] = field(default_factory=dict)
    apps: dict[str, AppManifest] = field(default_factory=dict)
    app_state: dict[str, Any] = field(default_factory=dict)
    """Services an app builds for this context, keyed by app name (rule 3: no module globals)."""

    async def close(self) -> None:
        """Stop run tasks (their runs stay resumable), the parser pool and the store."""
        try:
            await self.runs.close()
            await self.sources.close()
        finally:
            await self.store.close()


async def open_kernel(
    *,
    policies: Mapping[str, Policy],
    lineup: str | None = None,
    db_path: Path | None = None,
    home: Path | None = None,
    llm: LLMGateway | None = None,
    parse_fn: ParseFn | None = None,
    manifests: Sequence[AppManifest] = (),
) -> KernelContext:
    """Open the kernel. ``lineup`` defaults to ``PROTONEO_LINEUP``; without one the
    gateway is ``LLM_BASE_URL``. A given ``llm`` is used as is, without discovery."""
    return await build_context(
        home or protoneo_home(), llm, policies=policies, lineup=lineup, db_path=db_path,
        parse_fn=parse_fn, manifests=manifests,
    )  # fmt: skip


async def build_context(
    home: Path,
    llm: LLMGateway | None = None,
    *,
    manifests: Sequence[AppManifest] = (),
    policies: Mapping[str, Policy] | None = None,
    lineup: str | None = None,
    db_path: Path | None = None,
    parse_fn: ParseFn | None = None,
) -> KernelContext:
    """Open the store with kernel migrations, then each app's, and wire the services.

    The database defaults to ``PROTONEO_DB`` or ``<home>/data/protoneo.db``.
    ``policies`` are registered before the manifests' own policies. The kernel
    ``GenericPolicy`` is always registered as ``generic`` unless ``policies``
    names another one, so a run works with no app installed.
    """
    chosen = lineup or os.environ.get("PROTONEO_LINEUP") or None
    loaded = Lineup.load(chosen, home=home) if chosen else None
    gateway = llm if llm is not None else await _gateway(loaded)
    path = db_path or default_db_path({**os.environ, "PROTONEO_HOME": str(home)})
    store = await Store.open(path)
    try:
        registered = {GenericPolicy.name: GenericPolicy(), **(policies or {})}
        ctx = _wire(home, store, gateway, loaded, registered, parse_fn)
        for manifest in manifests:
            await migrate_app(ctx, manifest)
        for manifest in manifests:
            register_app(ctx, manifest)
        return ctx
    except BaseException:
        await store.close()
        raise


async def _gateway(lineup: Lineup | None) -> LLMGateway:
    if lineup is None:
        base = os.environ.get("LLM_BASE_URL")
        if not base:
            raise ValidationFailed("no gateway: set LLM_BASE_URL or name a lineup")
        gateway = LiteLLMGateway.for_openai_compatible(base, os.environ.get("LLM_API_KEY"))
        await gateway.discover()
        return gateway
    base, key = lineup.endpoint()
    gateway = LiteLLMGateway.for_openai_compatible(base, key, model_info=lineup.model_infos())
    found = await gateway.discover()
    problems = lineup.validate_against(found)
    if problems:
        raise ValidationFailed(
            f"lineup {lineup.name!r} does not match the gateway at {base}", errors=problems
        )
    return gateway


def _wire(
    home: Path,
    store: Store,
    llm: LLMGateway,
    lineup: Lineup | None,
    policies: dict[str, Policy],
    parse_fn: ParseFn | None,
) -> KernelContext:
    sources = SourceService(store, parse_fn=parse_fn)

    async def spans_for(source_ids: list[str]) -> list[Span]:
        return [span for sid in source_ids for span in await sources.spans(sid)]

    events, tokens = EventService(store), TokenHub()
    protocols, tools = default_registry(), default_tool_registry()
    runs = RunService(
        store, llm=llm, policies=policies, protocols=protocols, tools=tools, events=events,
        tokens=tokens, spans_for=spans_for, lineup=lineup,
    )  # fmt: skip
    return KernelContext(
        home=home, store=store, sources=sources, runs=runs, llm=llm, lineup=lineup,
        tools=tools, protocols=protocols, events=events, tokens=tokens,
        reports=ReportBuilder(store, llm, tools), policies=policies,
        interviews=InterviewProbe(store, llm, tools, policies, spans_for, events=events),
    )  # fmt: skip
