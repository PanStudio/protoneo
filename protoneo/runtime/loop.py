"""The step loop (architecture §12.2).

``RunLoop.run`` drives one run until it stops, pauses or is cancelled. Every
iteration rebuilds ``RunState`` from the store, so the loop holds no state a
crash could lose. If the latest step still has pending or running turns,
exactly those are executed again (I-7: accepted turns are never re-run);
otherwise the protocol schedules the next step. Turns of a step run
concurrently under ``budget.max_concurrency`` and each commits on its own
(I-4). Pause is honored between steps. Cancel arrives as task cancellation
and is recorded by ``RunService.cancel``.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from typing import Protocol

from pydantic import BaseModel

from protoneo.core.clock import now, now_iso, to_iso
from protoneo.core.errors import NotFound
from protoneo.core.events import (
    HUMAN_TURN_AWAITING,
    RUN_CANCELLED,
    RUN_COMPLETED,
    RUN_FAILED,
    RUN_RESUMED,
    RUN_STARTED,
    RUN_STOPPED,
    STEP_COMPLETED,
)
from protoneo.core.spec import RunSpec, Span, Usage
from protoneo.core.turns import TurnKind, TurnRequest
from protoneo.ledger.reducer import reduce
from protoneo.ledger.state import LedgerState
from protoneo.llm.node_gate import PLAN_POSITION
from protoneo.participants.executor import TurnContext
from protoneo.participants.human import human_task
from protoneo.participants.outcome import TurnOutcome
from protoneo.policy.base import Policy
from protoneo.protocols.aggregate import aggregate_decisions, chair_decisions_from
from protoneo.protocols.base import Protocol as SchedulingProtocol
from protoneo.protocols.base import Step, Stop
from protoneo.protocols.registry import ProtocolRegistry
from protoneo.protocols.state import RunState, StepSummary, TurnSummary
from protoneo.runtime.budget import BudgetGate, budget_exceeded
from protoneo.runtime.commit import (
    _turn_row,
    commit_system_events,
    commit_turn,
    commit_turn_error,
    event_from_row,
    insert_step,
    set_turn_status,
)
from protoneo.runtime.events import EventService
from protoneo.runtime.memo import RunMemo, adjudicators
from protoneo.runtime.tokens import TokenHub
from protoneo.store import RunRow, StepRow, Store, TurnRow
from protoneo.tools.registry import ToolRegistry

__all__ = [
    "OPEN_TURN_STATUSES",
    "LoopDeps",
    "RunLoop",
    "SpansFor",
    "TurnRunner",
    "load_run_state",
    "spec_and_ledger",
    "state_from_rows",
    "state_of_run",
    "require_run",
]

OPEN_TURN_STATUSES: frozenset[str] = frozenset({"pending", "running"})
"""Turn statuses the loop executes (again) when it finds them in the latest step."""

SpansFor = Callable[[list[str]], Awaitable[list[Span]]]


class TurnRunner(Protocol):
    """What the loop needs of ``TurnExecutor``."""

    async def execute(self, req: TurnRequest, ctx: TurnContext) -> TurnOutcome: ...


@dataclass(frozen=True)
class LoopDeps:
    store: Store
    events: EventService
    tokens: TokenHub
    protocols: ProtocolRegistry
    policies: Mapping[str, Policy]
    tools: ToolRegistry
    runner: TurnRunner
    spans_for: SpansFor


async def require_run(store: Store, run_id: str) -> RunRow:
    run = await store.runs.get(run_id)
    if run is None:
        raise NotFound(f"run {run_id!r} not found")
    return run


async def load_run_state(store: Store, run_id: str, memo: RunMemo | None = None) -> RunState:
    """Rebuild the scheduling state of a run from its rows.

    With ``memo`` the spec and the reduced ledger come from it; the result is equal.
    """
    return await state_of_run(store, await require_run(store, run_id), memo)


async def spec_and_ledger(
    store: Store, run: RunRow, memo: RunMemo | None = None
) -> tuple[RunSpec, LedgerState]:
    """A run's parsed spec and reduced ledger, from ``memo`` when given."""
    if memo is not None:
        return memo.spec(run), await memo.ledger(run)
    spec = RunSpec.model_validate(run.spec)
    ledger = reduce(
        (event_from_row(r) for r in await store.ledger.read(run.run_id)),
        adjudicators=adjudicators(spec),
    )
    return spec, ledger


async def state_of_run(store: Store, run: RunRow, memo: RunMemo | None = None) -> RunState:
    """``load_run_state`` for a run row already in hand."""
    run_id = run.run_id
    spec, ledger = await spec_and_ledger(store, run, memo)
    step_rows = await store.steps.list_for_run(run_id)
    turn_rows = await store.turns.list_for_run(run_id)
    return state_from_rows(run, spec, ledger, step_rows, turn_rows)


def state_from_rows(
    run: RunRow,
    spec: RunSpec,
    ledger: LedgerState,
    step_rows: Sequence[StepRow],
    turn_rows: Sequence[TurnRow],
) -> RunState:
    """``state_of_run`` from the run's spec, ledger, step rows and turn rows already read."""
    steps = [
        StepSummary(
            step_index=s.step_index,
            protocol_path=s.protocol_path,
            as_of_seq=s.as_of_seq,
            status=s.status,
            turn_ids=[p["turn_id"] for p in s.plan],
        )
        for s in step_rows
    ]
    turns = {
        t.turn_id: TurnSummary(
            turn_id=t.turn_id,
            participant_id=t.participant_id,
            kind=TurnKind(t.kind),
            phase=t.phase,
            round=t.round,
            step_index=t.step_index or 0,
            status=t.status,  # type: ignore[arg-type]
        )
        for t in turn_rows
    }
    return RunState(
        run_id=run.run_id,
        spec=spec,
        ledger=ledger,
        turns=turns,
        steps=steps,
        usage=Usage.model_validate(run.usage or {}),
        next_step_index=len(steps),
    )


class RunLoop:
    """One pass of a run's life inside an executor task."""

    def __init__(self, deps: LoopDeps, run_id: str) -> None:
        self.deps = deps
        self.run_id = run_id
        self.store = deps.store
        self.wake_at: datetime | None = None
        """When the loop stopped to wait for humans until a deadline, that deadline."""

    async def run(self) -> None:
        run = await require_run(self.store, self.run_id)
        if run.status in ("created", "queued"):
            await self._mark_started()
        elif run.status == "awaiting_human":
            async with self.deps.events.tx() as etx:
                await self.store.runs.update_status(etx.tx, self.run_id, "running")
                await etx.emit(self.run_id, RUN_RESUMED, {"from": "awaiting_human"})
        elif run.status != "running":
            return
        run = await require_run(self.store, self.run_id)
        self.spec = RunSpec.model_validate(run.spec)
        self.protocol: SchedulingProtocol
        self.params: BaseModel
        self.protocol, self.params = self.deps.protocols.build(self.spec.protocol)
        self.policy = self.deps.policies[self.spec.policy]
        self.spans = await self.deps.spans_for(list(self.spec.sources))
        self.started_at = datetime.fromisoformat(run.started_at) if run.started_at else None
        while (await require_run(self.store, self.run_id)).status == "running":
            if not await self._advance():
                return

    async def _mark_started(self) -> None:
        async with self.deps.events.tx() as etx:
            await self.store.runs.update_status(
                etx.tx, self.run_id, "running", started_at=now_iso()
            )
            await etx.emit(self.run_id, RUN_STARTED, {})

    async def _advance(self) -> bool:
        """Run one step. False when the run has stopped."""
        state = await load_run_state(self.store, self.run_id)
        latest = state.latest_step()
        if latest is not None:
            waiting = [t for t in state.step_turns(latest) if t.status == "awaiting_human"]
            if waiting:
                return await self._skip_or_wait(latest.step_index, [t.turn_id for t in waiting])
        requests = await self._open_requests(state, latest)
        if latest is not None and requests:
            step_index = latest.step_index
        else:
            if latest is not None and latest.status == "running":
                await self._close_step(latest.step_index, None)
            decision = self.protocol.next(state, self.params)
            if isinstance(decision, Stop):
                await self._finish(state, decision)
                return False
            spent = budget_exceeded(self.spec.budget, state.usage, self.started_at)
            if spent is not None:
                await self._finish(state, Stop(reason="budget", detail=spent))
                return False
            step_index, requests = state.next_step_index, decision.requests
            await insert_step(
                self.deps.events, self.store, self.run_id, step_index, requests,
                protocol_path=decision.protocol_path, as_of_seq=state.ledger.seq,
                human_wait=decision.human_wait, human_deadline=_deadline(decision),
            )  # fmt: skip
        gate = BudgetGate(self.spec.budget, state.usage, self.started_at)
        await self._execute(state, step_index, requests, gate)
        if gate.tripped is None and await self._awaiting(step_index):
            return True  # the next pass waits for the humans; the step stays open
        await self._close_step(step_index, gate.tripped)
        if gate.tripped is not None:
            state = await load_run_state(self.store, self.run_id)
            await self._finish(state, Stop(reason="budget", detail=gate.tripped))
            return False
        return True

    async def _awaiting(self, step_index: int) -> bool:
        turns = await self.store.turns.list_for_run(self.run_id)
        return any(t.step_index == step_index and t.status == "awaiting_human" for t in turns)

    async def _skip_or_wait(self, step_index: int, waiting: list[str]) -> bool:
        """Skip the open human turns of a ``skip_after`` step past its deadline (True:
        continue), or stop the loop until a human answers or the deadline (False)."""
        row = await self.store.steps.get(self.run_id, step_index)
        deadline = (
            datetime.fromisoformat(row.human_deadline)
            if row is not None and row.human_wait == "skip_after" and row.human_deadline
            else None
        )
        if row is not None and deadline is not None and now() >= deadline:
            plan = {p["turn_id"]: TurnRequest.model_validate(p) for p in row.plan}
            for turn_id in waiting:
                await set_turn_status(self.store, self.run_id, step_index, plan[turn_id], "skipped")
            return True
        self.wake_at = deadline
        async with self.store.tx() as tx:
            await self.store.runs.update_status(tx, self.run_id, "awaiting_human")
        return False

    async def _await_human(self, step_index: int, req: TurnRequest, ctx: TurnContext) -> None:
        """Open a human turn: status ``awaiting_human`` and the task for the UI."""
        async with self.deps.events.tx() as etx:
            await self.store.turns.upsert(
                etx.tx, _turn_row(self.run_id, step_index, req, status="awaiting_human")
            )
            await etx.emit(self.run_id, HUMAN_TURN_AWAITING, human_task(req, ctx))

    async def _open_requests(
        self, state: RunState, latest: StepSummary | None
    ) -> list[TurnRequest]:
        if latest is None:
            return []
        open_ids = {t.turn_id for t in state.step_turns(latest) if t.status in OPEN_TURN_STATUSES}
        if not open_ids:
            return []
        row = await self.store.steps.get(self.run_id, latest.step_index)
        plan = row.plan if row is not None else []
        return [TurnRequest.model_validate(p) for p in plan if p["turn_id"] in open_ids]

    async def _execute(
        self, state: RunState, step_index: int, requests: Sequence[TurnRequest], gate: BudgetGate
    ) -> None:
        """Run the step's turns concurrently and commit them in plan order.

        Committing in completion order would make the ledger order, and so every
        later prompt, depend on model latency; a run could not replay exactly
        from its seed plus a cassette (rule 14). A finished turn therefore waits
        for the turns planned before it, outside the concurrency limit.

        Turns take their concurrency slot grouped by model (D-43), so a node that
        holds one model loads each model once per step even when the step has
        more turns than slots. ``asyncio.Semaphore`` admits waiters in the order
        they queued, and tasks start in creation order, so creating the tasks in
        admission order is the whole mechanism. The node gate ranks its waiters
        by the same position.
        """
        sem = asyncio.Semaphore(self.spec.budget.max_concurrency)
        done = [asyncio.Event() for _ in requests]

        async def one(rank: int, index: int, req: TurnRequest) -> None:
            PLAN_POSITION.set((step_index, rank))
            admitted = False
            try:
                async with sem:
                    admitted = gate.admit()
                    if not admitted:
                        await set_turn_status(self.store, self.run_id, step_index, req, "skipped")
                        return
                    commit = await self._turn(state, step_index, req, gate)
                if index:
                    await done[index - 1].wait()
                await commit()
            finally:
                # The gate counts a turn in flight until its usage is committed.
                if admitted:
                    gate.release()
                done[index].set()

        try:
            async with asyncio.TaskGroup() as group:
                for rank, index in enumerate(self._admission_order(requests)):
                    group.create_task(one(rank, index, requests[index]))
        except ExceptionGroup as group_error:
            # Surface the first failure (a commit fault, say) rather than the wrapper.
            raise group_error.exceptions[0] from group_error

    def _admission_order(self, requests: Sequence[TurnRequest]) -> list[int]:
        """Plan indexes grouped by the model each turn runs on, the groups in order of
        their first planned turn, plan order within a group. A pure function of the plan."""
        first: dict[str | None, int] = {}
        model = [self.spec.participant(r.participant_id).model for r in requests]
        for index, m in enumerate(model):
            first.setdefault(m, index)
        return sorted(range(len(requests)), key=lambda i: (first[model[i]], i))

    async def _turn(
        self, state: RunState, step_index: int, req: TurnRequest, gate: BudgetGate
    ) -> Callable[[], Awaitable[object]]:
        """Execute ``req`` and return the call that commits its outcome or its error."""
        deps = self.deps
        ctx = TurnContext(
            run_id=self.run_id, spec=self.spec,
            participant=self.spec.participant(req.participant_id),
            ledger=state.ledger, spans=self.spans, store=self.store, policy=self.policy,
            tools=deps.tools, on_token=partial(deps.tokens.publish, req.turn_id),
        )  # fmt: skip
        if ctx.participant.kind == "human":
            await self._await_human(step_index, req, ctx)
            return _nothing
        await set_turn_status(self.store, self.run_id, step_index, req, "running")
        try:
            outcome = await deps.runner.execute(req, ctx)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            return partial(
                commit_turn_error, deps.events, self.store, self.run_id, step_index, req, error,
                gate,
            )  # fmt: skip
        finally:
            deps.tokens.close(req.turn_id)
        return partial(
            commit_turn, deps.events, self.store, self.run_id, step_index, req, outcome, gate
        )

    async def _close_step(self, step_index: int, tripped: str | None) -> None:
        status = "completed" if tripped is None else "stopped"
        async with self.deps.events.tx() as etx:
            await self.store.steps.update_status(
                etx.tx, self.run_id, step_index, status, finished_at=now_iso()
            )
            data = {"step_index": step_index, "status": status}
            await etx.emit(self.run_id, STEP_COMPLETED, data)

    async def _finish(self, state: RunState, stop: Stop) -> None:
        """Commit the kernel decisions and the run's final status in one transaction."""
        spec = self.spec
        chairs = chair_decisions_from(state.ledger, spec.participants)
        drafts = aggregate_decisions(state.ledger, spec.criteria, chair_decisions=chairs)
        status, closing = {
            "quorum_failed": ("failed", RUN_FAILED),
            "cancelled": ("cancelled", RUN_CANCELLED),
        }.get(stop.reason, ("completed", RUN_COMPLETED))
        async with self.deps.events.tx() as etx:
            stored = await commit_system_events(etx, self.store, self.run_id, drafts)
            await self.store.runs.update_status(
                etx.tx, self.run_id, status,
                stop_reason=f"{stop.reason}: {stop.detail}" if stop.detail else stop.reason,
                error=(stop.detail or stop.reason) if status == "failed" else None,
                finished_at=now_iso(),
            )  # fmt: skip
            data = {"reason": stop.reason, "detail": stop.detail}
            await etx.emit(self.run_id, RUN_STOPPED, data)
            decisions = [r.event_id for r in stored]
            await etx.emit(self.run_id, closing, data | {"decisions": decisions})


async def _nothing() -> None:
    """The commit of a human turn at dispatch: its answer commits through respond_human."""


def _deadline(step: Step) -> str | None:
    if step.human_wait != "skip_after" or step.human_timeout_s is None:
        return None
    return to_iso(now() + timedelta(seconds=step.human_timeout_s))
