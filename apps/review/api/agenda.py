"""The gate agenda, mounted at ``/api/v1/apps/review``.

    GET  /jobs/{id}/agenda            the agenda computed from the record, with the open gate
    POST /jobs/{id}/agenda/continue   puts the chair's picks to the panel and passes the gate

Each picked item becomes a question to its seats, and a note tagged for chair scope lets
the debate argue only what the chair chose (D-36). Picking nothing skips the debate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from apps.review.agenda import AgendaItem, build_agenda
from apps.review.chair import CHAIR_ID
from apps.review.jobs import JobStore
from protoneo.sdk import CHAIR_SCOPE, Citation, Conflict, KernelContext

__all__ = ["agenda_router"]


@dataclass
class _ChairItem:
    """The fields ``intervene`` reads."""

    text: str
    kind: Literal["note", "question", "challenge", "answer"] = "question"
    addressed_to: list[str] = field(default_factory=list)
    targets: list[str] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    participant_id: str | None = None


class AgendaView(BaseModel):
    gate_open: bool
    gate_turn_id: str | None
    items: list[AgendaItem]


class AddedItem(BaseModel):
    text: str = Field(min_length=1)
    addressed_to: list[str] = []


class ContinueRequest(BaseModel):
    selected: list[str] = []
    """Item ids the chair wants argued."""
    notes: dict[str, str] = {}
    """A chair's extra words on an item, by item id."""
    added: list[AddedItem] = []


async def _open_gate(ctx: KernelContext, run_id: str) -> Any | None:
    turns = await ctx.store.turns.list_for_run(run_id)
    return next(
        (t for t in turns if t.status == "awaiting_human" and t.participant_id == CHAIR_ID), None
    )


def _panel(spec: Any) -> list[str]:
    return [p.participant_id for p in spec.participants if "respond" in p.capabilities]


async def _agenda(ctx: KernelContext, job_id: str) -> tuple[Any, AgendaView]:
    job = await JobStore(ctx).get(job_id)
    state = await ctx.runs.state(job.run_id)
    gate = await _open_gate(ctx, job.run_id)
    spans = {s.span_id: s.text for sid in state.spec.sources for s in await ctx.sources.spans(sid)}
    items = build_agenda(state.ledger, state.spec.criteria, _panel(state.spec), spans=spans)
    view = AgendaView(
        gate_open=gate is not None, gate_turn_id=gate.turn_id if gate else None, items=items
    )
    return job, view


def _question(item: AgendaItem, note: str | None) -> _ChairItem:
    base = {
        "contested": "The panel split on this. Cite the evidence your score rests on, and say "
        "whether the strongest point on the other side holds against the source.",
        "weakness": "Does the source support this concern as stated, including its qualifiers, "
        "the setup, captions and footnotes? Cite the passage that settles it, and say what it "
        "means for the claim if it holds.",
        "strength": "Does the source support this strength as stated? Cite the passage that "
        "settles it, and say what limits it if any.",
        "reject_case": "Does this case for rejection hold? Cite the passage that settles it.",
        "unverified": "This quote does not match the paper. Correct it or retract the claim.",
    }[item.kind]
    text = f"{item.title}\n\n{note}" if note else f"{item.title}\n\n{base}"
    if item.qualifier:
        text += (
            f'\n\nIts quote stops before the authors\' qualifier: "{item.qualifier}". '
            "Weigh the case against the whole sentence."
        )
    citations = (
        [Citation(span_id=item.span_id, quote=item.quote)] if item.span_id and item.quote else []
    )
    return _ChairItem(
        text=text, addressed_to=item.ask, targets=item.event_ids, citations=citations
    )


def _scope_note(count: int) -> dict[str, Any]:
    items = "1 item" if count == 1 else f"{count} items"
    return {
        "local_id": "agenda", "kind": "note", "targets": [], "addressed_to": [],
        "criterion_id": None, "text": f"The chair set the debate agenda: {items}.",
        "value": None, "confidence": None, "citations": [], "tags": [CHAIR_SCOPE],
        "ext": {"outcome": None, "agenda": None},
    }  # fmt: skip


def agenda_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["review"])

    @router.get("/jobs/{job_id}/agenda")
    async def get_agenda(job_id: str) -> AgendaView:
        return (await _agenda(ctx, job_id))[1]

    @router.post("/jobs/{job_id}/agenda/continue", status_code=202)
    async def continue_gate(job_id: str, body: ContinueRequest) -> AgendaView:
        job, view = await _agenda(ctx, job_id)
        if view.gate_turn_id is None:
            raise Conflict("this review is not waiting at its agenda gate")
        by_id = {i.item_id: i for i in view.items}
        unknown = [s for s in body.selected if s not in by_id]
        if unknown:
            raise Conflict(f"unknown agenda items: {unknown}")
        for item_id in body.selected:
            item = by_id[item_id]
            await ctx.runs.intervene(job.run_id, _question(item, body.notes.get(item_id)))
        for added in body.added:
            panel = added.addressed_to or _panel((await ctx.runs.state(job.run_id)).spec)
            await ctx.runs.intervene(
                job.run_id, _ChairItem(text=added.text, addressed_to=panel)
            )
        count = len(body.selected) + len(body.added)
        await ctx.runs.respond_human(
            job.run_id, view.gate_turn_id, {"output": {"events": [_scope_note(count)]}}
        )
        return (await _agenda(ctx, job_id))[1]

    return router
