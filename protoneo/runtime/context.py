"""KernelContext: the one construction point for kernel services (architecture §15.2).

``open_kernel`` opens the store, loads the lineup, builds and checks the LLM
gateway, and wires the services. The gateway dispatches ``codex/`` routes to
the ChatGPT subscription adapter and the rest to the LiteLLM gateway. With
``degraded_ok`` (the server) an unreachable or mismatched gateway does not
abort startup: ``gateway_health`` records why and the server keeps serving.
The CLI and the API server each build one context and pass it down; nothing
reads a module global (rule 3). Tests inject ``llm`` (a ``ScriptedLLM``) and
``parse_fn`` so no network or worker process is involved.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping, Sequence
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel

from protoneo.core.errors import ProtoNeoError, ValidationFailed
from protoneo.core.spec import LLMCacheMode, Span
from protoneo.ensemble.runner import EnsembleRunner
from protoneo.llm.active import ActiveLineup, Declares
from protoneo.llm.auth_store import AuthStore
from protoneo.llm.cache import CachedGateway, parse_cache_mode
from protoneo.llm.codex_login import LoginFlows
from protoneo.llm.codex_oauth import CodexAuth
from protoneo.llm.errors import sanitize_error_message
from protoneo.llm.gateway import LLMGateway
from protoneo.llm.gateway_claude_sdk import CLAUDE_PREFIX, ClaudeSdkGateway
from protoneo.llm.gateway_codex import CODEX_PREFIX, CodexGateway
from protoneo.llm.gateway_composite import CompositeGateway, UnavailableGateway
from protoneo.llm.gateway_litellm import LiteLLMGateway
from protoneo.llm.lineup import Lineup
from protoneo.llm.node_gate import NodeGate
from protoneo.llm.vision import image_describer
from protoneo.policy.base import Policy
from protoneo.policy.generic import GenericPolicy
from protoneo.probes.interview import InterviewProbe
from protoneo.probes.reader import Reader
from protoneo.probes.report import ReportBuilder
from protoneo.protocols.registry import ProtocolRegistry, default_registry
from protoneo.runtime.events import EventService, gate_reporter
from protoneo.runtime.manifest import AppManifest, migrate_app, register_app
from protoneo.runtime.service import RunService
from protoneo.runtime.tokens import TokenHub
from protoneo.sources.notes import NoteBook
from protoneo.sources.service import ParseFn, SourceService
from protoneo.store import Store
from protoneo.store.paths import db_path as default_db_path
from protoneo.store.paths import protoneo_home
from protoneo.tools.registry import ToolRegistry, default_tool_registry

__all__ = ["GatewayHealth", "KernelContext", "build_context", "open_kernel"]

log = logging.getLogger(__name__)


class GatewayHealth(BaseModel):
    """How the model gateway came up. ``ok`` unless startup had to degrade."""

    state: Literal["ok", "degraded", "unavailable"] = "ok"
    detail: str | None = None
    errors: list[str] = []


@dataclass(frozen=True)
class KernelContext:
    home: Path
    store: Store
    sources: SourceService
    runs: RunService
    llm: LLMGateway
    lineups: ActiveLineup
    """The active lineup; ``lineup`` reads it. Settings can switch it while serving."""
    tools: ToolRegistry
    protocols: ProtocolRegistry
    events: EventService
    tokens: TokenHub
    reports: ReportBuilder
    interviews: InterviewProbe
    ensembles: EnsembleRunner
    gateway_health: GatewayHealth
    subscriptions: CodexAuth
    logins: LoginFlows
    codex: CodexGateway
    claude_sdk: ClaudeSdkGateway
    node_gate: NodeGate | None
    """The per-node model gate inside ``llm`` (D-43); None when a gateway was injected."""
    gateway: LiteLLMGateway | None
    """The lineup's OpenAI-compatible gateway, for listing the routes it serves."""
    http_transport: httpx.AsyncBaseTransport | None
    notes: NoteBook
    reader: Reader
    # Kernel-owned registries filled while apps register. ``policies`` is the
    # same dict the RunService reads, so policies built from manifest
    # factories (which need this context) reach runs without a module global.
    policies: dict[str, Policy] = field(default_factory=dict)
    llm_cache: LLMCacheMode = "off"
    """The cache mode ``llm`` runs in (architecture section 13)."""
    apps: dict[str, AppManifest] = field(default_factory=dict)
    app_state: dict[str, Any] = field(default_factory=dict)
    """Services an app builds for this context, keyed by app name (rule 3: no module globals)."""

    @property
    def lineup(self) -> Lineup | None:
        return self.lineups.current

    async def close(self) -> None:
        """Stop reader answers (stored as interrupted), run tasks (their runs stay
        resumable), the parser pool and the store."""
        async with AsyncExitStack() as stack:
            stack.push_async_callback(self.store.close)
            stack.push_async_callback(self.sources.close)
            stack.push_async_callback(self.runs.close)
            stack.push_async_callback(self.logins.close)
            stack.push_async_callback(self.reader.close)


async def open_kernel(
    *,
    policies: Mapping[str, Policy],
    lineup: str | None = None,
    db_path: Path | None = None,
    home: Path | None = None,
    llm: LLMGateway | None = None,
    parse_fn: ParseFn | None = None,
    manifests: Sequence[AppManifest] = (),
    llm_cache: LLMCacheMode | None = None,
) -> KernelContext:
    """Open the kernel. ``lineup`` defaults to ``PROTONEO_LINEUP``; without one the
    gateway is ``LLM_BASE_URL``. A given ``llm`` is used as is, without discovery.
    ``llm_cache`` defaults to ``PROTONEO_LLM_CACHE``, then ``off``."""
    return await build_context(
        home or protoneo_home(), llm, policies=policies, lineup=lineup, db_path=db_path,
        parse_fn=parse_fn, manifests=manifests, llm_cache=llm_cache,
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
    degraded_ok: bool = False,
    http_transport: httpx.AsyncBaseTransport | None = None,
    llm_cache: LLMCacheMode | None = None,
    default_llm_cache: LLMCacheMode = "off",
) -> KernelContext:
    """Open the store with kernel migrations, then each app's, and wire the services.

    The database defaults to ``PROTONEO_DB`` or ``<home>/data/protoneo.db``.
    ``policies`` are registered before the manifests' own policies. The kernel
    ``GenericPolicy`` is always registered as ``generic`` unless ``policies``
    names another one, so a run works with no app installed. ``degraded_ok``
    turns gateway startup failures into ``gateway_health`` instead of errors.
    ``http_transport`` replaces the network for subscription login and calls.
    ``llm_cache`` (default ``PROTONEO_LLM_CACHE``, then ``default_llm_cache``)
    wraps the gateway in a ``CachedGateway``. ``protoneo serve`` passes
    ``capture`` as the default so every served run keeps its cassette. Under
    ``replay_strict`` no gateway is contacted, so a replay runs offline with
    the lineup's declared models.
    """
    auth = CodexAuth(AuthStore(home), transport=http_transport)
    codex = CodexGateway(auth, transport=http_transport)
    loaded, health = _load_lineup(home, lineup, degraded_ok)
    declared = loaded.model_infos() if loaded is not None else {}
    claude_sdk = ClaudeSdkGateway(declared=declared)
    mode = parse_cache_mode(llm_cache or os.environ.get("PROTONEO_LLM_CACHE") or default_llm_cache)
    gateway = llm
    node_gate: NodeGate | None = None
    declares: tuple[Declares, ...] = ()
    served: LiteLLMGateway | None = None
    if gateway is None:
        if mode == "replay_strict":
            default: LLMGateway = UnavailableGateway("replay_strict makes no model calls", declared)
        else:
            health, default = await _default_gateway(loaded, health, degraded_ok)
        composite = CompositeGateway(default, {CODEX_PREFIX: codex, CLAUDE_PREFIX: claude_sdk})
        # Inside the cache, so a cached answer never waits for a node (D-43).
        node_gate = NodeGate(composite, loaded.node_slots() if loaded is not None else {})
        declares = (default, claude_sdk) if isinstance(default, Declares) else (claude_sdk,)
        served = default if isinstance(default, LiteLLMGateway) else None
        gateway = node_gate
    path = db_path or default_db_path({**os.environ, "PROTONEO_HOME": str(home)})
    store = await Store.open(path)
    try:
        if mode != "off":
            gateway = CachedGateway(gateway, store, mode)
        registered = {GenericPolicy.name: GenericPolicy(), **(policies or {})}
        ctx = _wire(
            home, store, gateway, loaded, registered, parse_fn,
            _Extras(health, auth, codex, claude_sdk, http_transport, mode, node_gate, declares,
                    served),
        )  # fmt: skip
        if node_gate is not None:
            node_gate.on_wait = gate_reporter(ctx.events)
        for manifest in sorted(manifests, key=lambda item: item.name):
            await migrate_app(ctx, manifest)
        for manifest in manifests:
            register_app(ctx, manifest)
        return ctx
    except BaseException:
        await store.close()
        raise


def _load_lineup(
    home: Path, lineup: str | None, degraded_ok: bool
) -> tuple[Lineup | None, GatewayHealth]:
    chosen = lineup or os.environ.get("PROTONEO_LINEUP") or None
    try:
        return (Lineup.load(chosen, home=home) if chosen else None), GatewayHealth()
    except ProtoNeoError as exc:
        if not degraded_ok:
            raise
        return None, _unhealthy("unavailable", exc)


async def _default_gateway(
    loaded: Lineup | None, health: GatewayHealth, degraded_ok: bool
) -> tuple[GatewayHealth, LLMGateway]:
    if health.state != "ok":
        return health, UnavailableGateway(health.detail or "no lineup")
    try:
        gateway, problems = await _gateway(loaded)
    except Exception as exc:
        if not degraded_ok:
            raise
        infos = loaded.model_infos() if loaded is not None else {}
        return _unhealthy("unavailable", exc), UnavailableGateway(str(exc), infos)
    if not problems:
        return GatewayHealth(), gateway
    assert loaded is not None
    error = ValidationFailed(
        f"lineup {loaded.name!r} does not match the gateway at {gateway.api_base}",
        errors=problems,
    )
    if not degraded_ok:
        raise error
    return _unhealthy("degraded", error), gateway


def _unhealthy(state: Literal["degraded", "unavailable"], exc: Exception) -> GatewayHealth:
    detail = exc.detail if isinstance(exc, ProtoNeoError) else sanitize_error_message(exc)
    errors = list(getattr(exc, "errors", []) or [])
    log.warning("model gateway %s: %s%s", state, detail, "".join(f"\n  - {e}" for e in errors))
    return GatewayHealth(state=state, detail=detail, errors=errors)


async def _gateway(lineup: Lineup | None) -> tuple[LiteLLMGateway, list[str]]:
    """The LiteLLM gateway and the lineup problems discovery found.

    A missing URL raises. An unreachable gateway raises from discovery; the
    caller decides whether that stops startup.
    """
    if lineup is None:
        base = os.environ.get("LLM_BASE_URL")
        if not base:
            raise ValidationFailed("no gateway: set LLM_BASE_URL or name a lineup")
        gateway = LiteLLMGateway.for_openai_compatible(base, os.environ.get("LLM_API_KEY"))
        await _discover(gateway)
        return gateway, []
    base, key = lineup.endpoint()
    gateway = LiteLLMGateway.for_openai_compatible(base, key, model_info=lineup.model_infos())
    found = await _discover(gateway)
    return gateway, lineup.validate_against(found)


async def _discover(gateway: LiteLLMGateway) -> frozenset[str]:
    """The routes the endpoint serves. Lineup-declared routes it does not list are missing."""
    try:
        await gateway.discover()
        return gateway.served
    except Exception as exc:
        raise ConnectionError(
            f"the gateway at {gateway.api_base} is unreachable: {sanitize_error_message(exc)}"
        ) from exc


@dataclass(frozen=True)
class _Extras:
    health: GatewayHealth
    auth: CodexAuth
    codex: CodexGateway
    claude_sdk: ClaudeSdkGateway
    transport: httpx.AsyncBaseTransport | None
    llm_cache: LLMCacheMode
    node_gate: NodeGate | None
    declares: tuple[Declares, ...] = ()
    gateway: LiteLLMGateway | None = None


def _wire(
    home: Path,
    store: Store,
    llm: LLMGateway,
    lineup: Lineup | None,
    policies: dict[str, Policy],
    parse_fn: ParseFn | None,
    extras: _Extras,
) -> KernelContext:
    sources = SourceService(store, parse_fn=parse_fn, describe=image_describer(llm))

    async def spans_for(source_ids: list[str]) -> list[Span]:
        return [span for sid in source_ids for span in await sources.spans(sid)]

    async def ingest_transcript(text: str, title: str) -> list[Span]:
        row = await sources.ingest_text(text, title=title, kind="transcript")
        if row.status != "ready":
            raise ValidationFailed(f"the transcript {title!r} did not ingest: {row.error}")
        return await sources.spans(row.source_id)

    lineups = ActiveLineup(lineup, gateways=extras.declares, node_gate=extras.node_gate)
    events, tokens = EventService(store), TokenHub()
    protocols, tools = default_registry(), default_tool_registry()
    runs = RunService(
        store, llm=llm, policies=policies, protocols=protocols, tools=tools, events=events,
        tokens=tokens, spans_for=spans_for, lineup=lineups, ingest_text=ingest_transcript,
    )  # fmt: skip
    return KernelContext(
        home=home, store=store, sources=sources, runs=runs, llm=llm, lineups=lineups,
        tools=tools, protocols=protocols, events=events, tokens=tokens,
        reports=ReportBuilder(store, llm, tools), policies=policies,
        ensembles=EnsembleRunner(store, runs, lineups),
        interviews=InterviewProbe(store, llm, tools, policies, spans_for, events=events),
        gateway_health=extras.health, subscriptions=extras.auth,
        logins=LoginFlows(extras.auth), codex=extras.codex, claude_sdk=extras.claude_sdk,
        http_transport=extras.transport, node_gate=extras.node_gate, gateway=extras.gateway,
        llm_cache=extras.llm_cache, notes=NoteBook(store, sources),
        reader=Reader(store, sources, llm, lineups),
    )  # fmt: skip
