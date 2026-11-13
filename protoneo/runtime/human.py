"""Humans in a running deliberation (§8.5): answers, interventions, imported assessments.

``respond`` answers a turn in ``awaiting_human``. A structured ``output`` is checked like
any model answer; free ``text`` becomes a transcript source that the run's clerk turns
into events citing it. An accepted answer commits as the human's turn and the run
continues. ``task`` is what such a turn asks of the human, for a client that was not
listening when it opened. ``intervene`` adds a chair's note, question, challenge or answer,
which the protocol sees on its next call; passages it cites are verified like any quote.
``import_assessment`` records an assessment a human wrote before the run through the same
clerk path.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import replace
from typing import Any, Literal, Protocol

from protoneo.core.errors import Conflict, NotFound, ValidationFailed
from protoneo.core.events import INTERVENTION, LEDGER_APPENDED
from protoneo.core.spec import Citation, ParticipantSpec, RunSpec, Span
from protoneo.core.turns import AgendaItem, TurnKind, TurnRequest
from protoneo.ledger.types import LedgerEvent, LedgerEventDraft
from protoneo.ledger.views import LedgerView
from protoneo.llm.gateway import LLMGateway
from protoneo.participants.executor import TurnContext, check_output
from protoneo.participants.human import attribute, clerk_for, clerk_request, human_task
from protoneo.participants.outcome import TurnOutcome
from protoneo.policy.validate import validate_drafts
from protoneo.protocols.state import TurnSummary
from protoneo.runtime.budget import BudgetGate
from protoneo.runtime.commit import commit_turn, event_from_row
from protoneo.runtime.loop import LoopDeps, load_run_state, require_run
from protoneo.sources.verify import SpanLookup, event_verification, verify_citations
from protoneo.store import LedgerRow

__all__ = ["HumanTurns", "IngestText", "Intervention"]

IngestText = Callable[[str, str], Awaitable[list[Span]]]
"""``(text, title)`` to the spans of a new ``transcript`` source."""

_TERMINAL = frozenset({"completed", "failed", "cancelled"})


class Intervention(Protocol):
    """What ``intervene`` needs; the API model satisfies it."""

    text: str
    addressed_to: list[str]
    kind: Literal["note", "question", "challenge", "answer"]
    targets: list[str]
    citations: list[Citation]
    participant_id: str | None


class HumanTurns:
    def __init__(
        self, deps: LoopDeps, llm: LLMGateway, ingest: IngestText,
        resume: Callable[[str], Awaitable[None]],
    ) -> None:  # fmt: skip
        self._deps, self._llm, self._ingest, self._resume = deps, llm, ingest, resume
        self._store = deps.store

    async def _open_turn(self, run_id: str, turn_id: str) -> tuple[TurnRequest, int]:
        """The request of a turn awaiting a human, and its step."""
        turn = await self._store.turns.get(run_id, turn_id)
        if turn is None:
            raise NotFound(f"turn {turn_id!r} not found in run {run_id}")
        if turn.status != "awaiting_human" or turn.step_index is None:
            raise Conflict(f"turn {turn_id} is {turn.status}, not awaiting a human")
        step = await self._store.steps.get(run_id, turn.step_index)
        plan = {p["turn_id"]: p for p in (step.plan if step is not None else [])}
        return TurnRequest.model_validate(plan[turn_id]), turn.step_index

    async def task(self, run_id: str, turn_id: str) -> dict[str, Any]:
        """What an open human turn asks: the payload of its ``human_turn_awaiting`` event."""
        req, _ = await self._open_turn(run_id, turn_id)
        ctx, _usage = await self._context(run_id, req.participant_id)
        return human_task(req, ctx)

    async def respond(self, run_id: str, turn_id: str, payload: Any) -> TurnSummary:
        """Answer an open human turn, or raise ``ValidationFailed`` with the violations."""
        req, step_index = await self._open_turn(run_id, turn_id)
        ctx, usage = await self._context(run_id, req.participant_id)
        if isinstance(payload, dict) and isinstance(payload.get("output"), dict):
            outcome = check_output(self._llm, req, ctx, payload["output"])
        elif isinstance(payload, dict) and str(payload.get("text") or "").strip():
            outcome = await self._clerk(req, ctx, str(payload["text"]))
        else:
            raise ValidationFailed('a response is {"output": {...}} or {"text": "..."}')
        await self._commit(run_id, step_index, req, outcome, ctx.spec, usage)
        await self._resume(run_id)
        return _summary(req, step_index)

    async def import_assessment(
        self, run_id: str, participant_id: str, text: str
    ) -> list[LedgerEvent]:
        """Record a human's pre-existing assessment as their events, citing ``text``."""
        ctx, usage = await self._context(run_id, participant_id)
        if ctx.participant.kind != "human":
            raise ValidationFailed(f"{participant_id} is not a human participant")
        done = await self._store.turns.list_for_run(run_id)
        n = sum(1 for t in done if t.participant_id == participant_id and t.phase == "import")
        req = TurnRequest(
            turn_id=f"t_import_{participant_id}_{n}", participant_id=participant_id,
            kind=TurnKind.ASSESS, phase="import", round=0, visibility="blind",
            protocol_path="import",
            agenda=[AgendaItem(kind="criterion", ref=c.criterion_id) for c in ctx.spec.criteria],
            as_of_seq=ctx.ledger.seq, instructions="Record this assessment written before the run.",
        )  # fmt: skip
        outcome = await self._clerk(req, ctx, text)
        rows = await self._commit(run_id, None, req, outcome, ctx.spec, usage)
        return [event_from_row(r) for r in rows]

    async def intervene(
        self, run_id: str, body: Intervention, ext: Mapping[str, Any] | None = None
    ) -> LedgerEvent:
        """A chair's note, question, challenge or answer, validated like a turn's events.

        Cited passages are checked mechanically (rule 6). With no citations the event is
        ``not_applicable`` rather than ``uncited``: the chair's word is not a claim about the
        source, so it can still open an item and stand as a basis for a stance change.
        ``ext`` is kept on the event, such as the id of the private note it came from.
        """
        ctx, _ = await self._context(run_id, None)
        chair = _chair(ctx.spec, body.participant_id)
        req = TurnRequest(
            turn_id="intervention", participant_id=chair.participant_id, kind=TurnKind.RESPOND,
            phase="intervention", round=0, visibility="open", as_of_seq=ctx.ledger.seq,
            protocol_path="intervention",
        )  # fmt: skip
        if body.kind == "answer" and not body.targets:
            raise ValidationFailed("an answer targets the question it answers")
        draft = LedgerEventDraft(
            local_id="i1", kind=body.kind, text=body.text, targets=list(body.targets),
            addressed_to=list(body.addressed_to), citations=list(body.citations),
        )  # fmt: skip
        view = LedgerView.build(
            ctx.ledger, viewer_id=chair.participant_id, visibility="open",
            participants=ctx.spec.participants, seed=ctx.spec.seed,
        )  # fmt: skip
        problems = validate_drafts([draft], req, view, ctx.spec, speaker=chair.participant_id)
        if problems:
            raise ValidationFailed("the intervention is not valid", errors=problems)
        checked = verify_citations(draft.citations, SpanLookup(ctx.spans), view.is_visible)
        row = LedgerRow(
            turn_id=None, speaker=chair.participant_id, kind=draft.kind, criterion_id=None,
            targets=draft.targets, addressed_to=draft.addressed_to, text=draft.text, value=None,
            confidence=None, citations=[c.model_dump(mode="json") for c in checked],
            verification=event_verification(draft.kind, checked) if checked else "not_applicable",
            tags=["intervention"], ext=dict(ext or {}),
        )  # fmt: skip
        async with self._deps.events.tx() as etx:
            stored = await self._store.ledger.append(etx.tx, run_id, [row])
            event = event_from_row(stored[0])
            await etx.emit(run_id, INTERVENTION, event.model_dump(mode="json"))
            appended = {"turn_id": None, "from_seq": stored[0].seq, "to_seq": stored[0].seq,
                        "event_ids": [stored[0].event_id]}  # fmt: skip
            await etx.emit(run_id, LEDGER_APPENDED, appended)
        return event

    async def _context(self, run_id: str, pid: str | None) -> tuple[TurnContext, Any]:
        run = await require_run(self._store, run_id)
        if run.status in _TERMINAL:
            raise Conflict(f"run {run_id} is {run.status}")
        spec = RunSpec.model_validate(run.spec)
        state = await load_run_state(self._store, run_id)
        participant = spec.participant(pid) if pid else spec.participants[0]
        ctx = TurnContext(
            run_id=run_id, spec=spec, participant=participant, ledger=state.ledger,
            spans=await self._deps.spans_for(list(spec.sources)), store=self._store,
            policy=self._deps.policies[spec.policy], tools=self._deps.tools,
        )  # fmt: skip
        return ctx, state.usage

    async def _clerk(self, req: TurnRequest, ctx: TurnContext, text: str) -> TurnOutcome:
        clerk = clerk_for(ctx.spec)
        if clerk is None:
            raise ValidationFailed(
                "this run has no clerk participant to read free text; answer with a "
                "structured output instead"
            )
        spans = await self._ingest(text, f"{req.participant_id}: answer to {req.turn_id}")
        creq = clerk_request(req, clerk, human_task(req, ctx)["prompt"])
        outcome = await self._deps.runner.execute(
            creq, replace(ctx, participant=clerk, spans=spans)
        )
        return attribute(outcome, req)

    async def _commit(
        self, run_id: str, step_index: int | None, req: TurnRequest, outcome: TurnOutcome,
        spec: RunSpec, usage: Any,
    ) -> list[LedgerRow]:  # fmt: skip
        if outcome.status != "accepted":
            problems = list(outcome.violations) or [outcome.error or "the answer was rejected"]
            raise ValidationFailed(
                "the answer was not accepted; fix every problem", errors=problems
            )
        gate = BudgetGate(spec.budget, usage, None)
        return await commit_turn(
            self._deps.events, self._store, run_id, step_index, req, outcome, gate
        )


def _chair(spec: RunSpec, pid: str | None) -> ParticipantSpec:
    humans = [p for p in spec.participants if p.kind == "human"]
    if pid is not None:
        found = next((p for p in humans if p.participant_id == pid), None)
        if found is None:
            raise ValidationFailed(f"{pid!r} is not a human participant of this run")
        return found
    chairs = [p for p in humans if p.role.lower() == "chair" or "moderate" in p.capabilities]
    if not chairs:
        raise Conflict("interventions come from a human chair, and this run has none")
    return chairs[0]


def _summary(req: TurnRequest, step_index: int) -> TurnSummary:
    return TurnSummary(
        turn_id=req.turn_id, participant_id=req.participant_id, kind=req.kind, phase=req.phase,
        round=req.round, step_index=step_index, status="accepted",
    )  # fmt: skip
