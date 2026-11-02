"""RunService: create, start, pause, resume and cancel runs (architecture §12.1).

Run lifecycle (§12.2): ``created`` → ``queued`` → ``running`` ⇄ ``paused``, and
``running`` → ``completed`` | ``failed`` | ``cancelled``. The service is
constructed once with its collaborators and passed around; it keeps no
module state (rule 3).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Collection, Mapping
from dataclasses import replace
from datetime import datetime
from typing import Any

from protoneo.core.canonical import to_plain
from protoneo.core.clock import now, now_iso
from protoneo.core.errors import ConfidentialityViolation, Conflict, NotFound, ValidationFailed
from protoneo.core.events import (
    RUN_CANCELLED,
    RUN_CREATED,
    RUN_FAILED,
    RUN_PAUSED,
    RUN_RESUMED,
    RUN_STOPPED,
)
from protoneo.core.ids import new_id
from protoneo.core.spec import ProtocolSpec, RunSpec, Span
from protoneo.ledger.types import LedgerEvent
from protoneo.llm.gateway import LLMGateway
from protoneo.llm.lineup import Lineup
from protoneo.participants.executor import TurnExecutor
from protoneo.policy.base import Policy
from protoneo.protocols.registry import ProtocolRegistry
from protoneo.protocols.state import RunState, TurnSummary
from protoneo.runtime.events import EventService
from protoneo.runtime.executor import InProcessExecutor
from protoneo.runtime.human import HumanTurns, IngestText, Intervention
from protoneo.runtime.loop import (
    LoopDeps,
    RunLoop,
    SpansFor,
    TurnRunner,
    load_run_state,
    require_run,
)
from protoneo.runtime.record import RunRecord, load_record
from protoneo.runtime.tokens import TokenHub
from protoneo.store import RunRow, Store
from protoneo.tools.registry import ToolRegistry

__all__ = ["RunService", "check_confidentiality", "phase_routes"]

log = logging.getLogger(__name__)

TERMINAL_RUN_STATUSES: frozenset[str] = frozenset({"completed", "failed", "cancelled"})
_OPEN_TURNS = frozenset({"pending", "running", "awaiting_human"})
_PHASE_CAPABILITY = {"independent": "assess", "vote": "assess", "moderated_debate": "respond"}


def check_confidentiality(spec: RunSpec, llm: LLMGateway, tools: ToolRegistry) -> None:
    """I-11: a confidential run uses no cloud model and no network tool."""
    if spec.confidentiality != "confidential":
        return
    problems: list[str] = []
    for p in spec.participants:
        if p.kind == "ai" and p.model and llm.capabilities(p.model).locality == "cloud":
            problems.append(f"participant {p.participant_id!r} uses cloud model {p.model!r}")
        for name in p.tools:
            try:
                network = tools.get(name).spec.network
            except NotFound:
                continue
            if network:
                problems.append(f"participant {p.participant_id!r} has network tool {name!r}")
    if problems:
        raise ConfidentialityViolation(
            "confidential runs use only local or LAN models and no network tools: "
            + "; ".join(problems),
            problems=problems,
        )


def phase_routes(spec: RunSpec) -> list[tuple[str, set[str]]]:
    """Per protocol phase, the model routes its turns will call (for D-24 ordering)."""
    raw = spec.protocol.params.get("phases") if spec.protocol.name == "sequence" else None
    phases = [ProtocolSpec.model_validate(p) for p in raw] if raw else [spec.protocol]
    out: list[tuple[str, set[str]]] = []
    for i, phase in enumerate(phases):
        if phase.name == "synthesize":
            chosen = phase.params.get("participant_id")
            caps: Collection[str] = {"synthesize"}
        else:
            chosen = None
            one = _PHASE_CAPABILITY.get(phase.name)
            caps = {one} if one else {"assess", "respond"}
        routes = {
            p.model
            for p in spec.participants
            if p.model
            and (p.participant_id == chosen if chosen else bool(p.capabilities & set(caps)))
        }
        out.append((f"{i}:{phase.name}", routes))
    return out


class RunService:
    def __init__(
        self,
        store: Store,
        *,
        llm: LLMGateway,
        policies: Mapping[str, Policy],
        protocols: ProtocolRegistry,
        tools: ToolRegistry,
        events: EventService,
        tokens: TokenHub,
        spans_for: SpansFor,
        executor_factory: Callable[[LLMGateway], TurnRunner] = TurnExecutor,
        lineup: Lineup | None = None,
        ingest_text: IngestText | None = None,
    ) -> None:
        self.store = store
        self.llm = llm
        self.policies = policies
        self.protocols = protocols
        self.tools = tools
        self.events = events
        self.tokens = tokens
        self.lineup = lineup
        self._deps = LoopDeps(
            store=store, events=events, tokens=tokens, protocols=protocols, policies=policies,
            tools=tools, runner=executor_factory(llm),
            spans_for=spans_for,
        )  # fmt: skip
        self.executor = InProcessExecutor(store, self._run, on_crash=self._crashed)
        self._timers: dict[str, asyncio.Task[None]] = {}
        self._humans = HumanTurns(self._deps, llm, ingest_text or _no_ingest, self._continue)

    async def _run(self, run_id: str) -> None:
        loop = RunLoop(self._deps, run_id)
        await loop.run()
        if loop.wake_at is not None:
            self._wake_at(run_id, loop.wake_at)

    def _wake_at(self, run_id: str, at: datetime) -> None:
        """Re-check a run waiting on humans when its skip_after deadline passes."""
        old = self._timers.pop(run_id, None)
        if old is not None:
            old.cancel()
        delay = max(0.0, (at - now()).total_seconds())
        self._timers[run_id] = asyncio.create_task(self._wake(run_id, delay))

    async def _wake(self, run_id: str, delay: float) -> None:
        await asyncio.sleep(delay)
        self._timers.pop(run_id, None)
        await self._continue(run_id)

    async def _continue(self, run_id: str) -> None:
        run = await self.store.runs.get(run_id)
        if run is not None and run.status in ("awaiting_human", "running"):
            await self.executor.submit(run_id)

    async def create(
        self,
        spec: RunSpec,
        *,
        app: str,
        parent_run_id: str | None = None,
        ensemble_id: str | None = None,
    ) -> RunRow:
        """Validate and store a run in status ``created``."""
        check_confidentiality(spec, self.llm, self.tools)
        if spec.policy not in self.policies:
            known = sorted(self.policies)
            raise ValidationFailed(f"unknown policy {spec.policy!r}; known: {known}")
        self.protocols.build(spec.protocol)
        warnings = self.lineup.order_conflicts(phase_routes(spec)) if self.lineup else []
        row = RunRow(
            run_id=new_id("run"), workspace_id=spec.workspace_id, app=app, spec=to_plain(spec),
            spec_hash=spec.spec_hash(), status="created", parent_run_id=parent_run_id,
            ensemble_id=ensemble_id, created_at=now_iso(),
        )  # fmt: skip
        async with self.events.tx() as etx:
            await self.store.runs.insert(etx.tx, row)
            data = {"app": app, "spec_hash": row.spec_hash, "warnings": warnings}
            await etx.emit(row.run_id, RUN_CREATED, data)
        return row

    async def start(self, run_id: str) -> None:
        """Queue a created run and hand it to the executor."""
        run = await require_run(self.store, run_id)
        if run.status != "created":
            raise Conflict(f"run {run_id} is {run.status}, not created")
        async with self.store.tx() as tx:
            await self.store.runs.update_status(tx, run_id, "queued")
        await self.executor.submit(run_id)

    async def run_until_done(self, run_id: str) -> RunRow:
        """Start or continue the run and wait until its task ends. Returns the run row."""
        run = await require_run(self.store, run_id)
        if run.status == "created":
            await self.start(run_id)
        elif run.status == "paused":
            await self.resume(run_id)
        elif run.status in ("queued", "running", "awaiting_human"):
            await self.executor.submit(run_id)
        await self.executor.wait(run_id)
        return await require_run(self.store, run_id)

    async def pause(self, run_id: str) -> None:
        """No new step starts after the current one."""
        run = await require_run(self.store, run_id)
        if run.status not in ("queued", "running"):
            raise Conflict(f"run {run_id} is {run.status}; only queued or running runs pause")
        async with self.events.tx() as etx:
            await self.store.runs.update_status(etx.tx, run_id, "paused")
            await etx.emit(run_id, RUN_PAUSED, {})

    async def resume(self, run_id: str) -> None:
        run = await require_run(self.store, run_id)
        if run.status != "paused":
            raise Conflict(f"run {run_id} is {run.status}, not paused")
        status = "running" if run.started_at else "queued"
        async with self.events.tx() as etx:
            await self.store.runs.update_status(etx.tx, run_id, status)
            await etx.emit(run_id, RUN_RESUMED, {})
        await self.executor.submit(run_id)

    async def cancel(self, run_id: str) -> None:
        """Stop the run now. Turns in flight and pending become ``cancelled``."""
        run = await require_run(self.store, run_id)
        if run.status == "cancelled":
            return
        if run.status in TERMINAL_RUN_STATUSES:
            raise Conflict(f"run {run_id} already {run.status}")
        await self.executor.cancel(run_id)
        turns = await self.store.turns.list_for_run(run_id)
        steps = await self.store.steps.list_for_run(run_id)
        stamp = now_iso()
        async with self.events.tx() as etx:
            for t in turns:
                if t.status in _OPEN_TURNS:
                    await self.store.turns.upsert(
                        etx.tx, replace(t, status="cancelled", finished_at=stamp)
                    )
            for s in steps:
                if s.status == "running":
                    await self.store.steps.update_status(
                        etx.tx, run_id, s.step_index, "cancelled", finished_at=stamp
                    )
            await self.store.runs.update_status(
                etx.tx, run_id, "cancelled", stop_reason="cancelled", finished_at=stamp
            )
            await etx.emit(run_id, RUN_STOPPED, {"reason": "cancelled", "detail": ""})
            await etx.emit(run_id, RUN_CANCELLED, {"reason": "cancelled", "detail": ""})

    async def state(self, run_id: str) -> RunState:
        return await load_run_state(self.store, run_id)

    async def record(self, run_id: str) -> RunRecord:
        """The run's durable record with metrics, for summaries and reports."""
        return await load_record(self.store, run_id, llm=self.llm)

    async def respond_human(self, run_id: str, turn_id: str, payload: Any) -> TurnSummary:
        """Answer a turn awaiting a human; the run then continues (§8.5)."""
        return await self._humans.respond(run_id, turn_id, payload)

    async def human_task(self, run_id: str, turn_id: str) -> dict[str, Any]:
        """What an open human turn asks of the human."""
        return await self._humans.task(run_id, turn_id)

    async def intervene(self, run_id: str, intervention: Intervention) -> LedgerEvent:
        """A human chair's note, question, challenge or answer, seen by the protocol's next call."""
        return await self._humans.intervene(run_id, intervention)

    async def import_assessment(
        self, run_id: str, participant_id: str, text: str
    ) -> list[LedgerEvent]:
        """A human's assessment written before the run, recorded as their events."""
        return await self._humans.import_assessment(run_id, participant_id, text)

    async def recover(self) -> list[str]:
        """Resume runs a previous process left queued or running."""
        return await self.executor.recover()

    async def close(self) -> None:
        """Stop every run task. Their runs resume on the next ``recover``."""
        for timer in self._timers.values():
            timer.cancel()
        self._timers.clear()
        await self.executor.shutdown()

    async def _crashed(self, run_id: str, exc: Exception) -> None:
        detail = f"{type(exc).__name__}: {exc}"
        async with self.events.tx() as etx:
            await self.store.runs.update_status(
                etx.tx, run_id, "failed", stop_reason="error", error=detail, finished_at=now_iso()
            )
            await etx.emit(run_id, RUN_FAILED, {"reason": "error", "detail": detail})


async def _no_ingest(text: str, title: str) -> list[Span]:
    raise ValidationFailed("this kernel was built without a source service for transcripts")
