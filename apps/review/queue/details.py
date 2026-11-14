"""What a Papers row shows beyond its queue item, for many jobs in one read.

Per job: the run's status, criteria and seats, the current stances and cruxes, and
the worksheet's standing (its status, the required fields still open, and which are
confirmed). The shapes follow the run, state and worksheet reads they stand in for,
so a row shows the same numbers from one request instead of three per job.
"""

from __future__ import annotations

import json

from pydantic import BaseModel

from apps.review.jobs import JobStore
from apps.review.orchestrate import program_for_run
from apps.review.programs import ReviewForm
from apps.review.worksheet.model import (
    ApprovalView,
    FieldState,
    Ruling,
    Status,
    StoredWorksheet,
    missing_fields,
)
from apps.review.worksheet.model import status_of as sheet_status
from apps.review.worksheet.signoff import digest
from apps.review.worksheet.store import WorksheetStore
from protoneo.sdk import (
    Criterion,
    Crux,
    KernelContext,
    LedgerState,
    ProtoNeoError,
    RunSpec,
    ScaleValue,
)

__all__ = ["MAX_DETAIL_JOBS", "PaperDetail", "PaperDetails", "paper_details"]

MAX_DETAIL_JOBS = 200


class PaperSeat(BaseModel):
    participant_id: str
    role: str
    kind: str
    model: str | None
    capabilities: list[str]


class PaperSpec(BaseModel):
    criteria: list[Criterion]
    participants: list[PaperSeat]


class PaperRun(BaseModel):
    run_id: str
    status: str
    stop_reason: str | None
    error: str | None
    spec: PaperSpec


class PaperStance(BaseModel):
    event_id: str
    seq: int
    value: ScaleValue | None
    confidence: float | None


class PaperState(BaseModel):
    as_of_seq: int
    stances: dict[str, dict[str, PaperStance]]
    """criterion_id -> participant_id -> current stance, as the run state read has it."""
    cruxes: list[Crux]


class SheetField(BaseModel):
    field_id: str
    required: bool
    confirmed: bool


class SheetStanding(BaseModel):
    status: Status
    missing: list[str]
    fields: list[SheetField]
    packet_key: str | None = None
    rulings: dict[str, Ruling] = {}
    approval: ApprovalView | None = None
    cruxes: list[str] = []
    """The panel's crux ids, keyed as the worksheet keys them."""


class PaperDetail(BaseModel):
    run: PaperRun
    state: PaperState
    worksheet: SheetStanding | None
    """None when the program has no review form."""


class PaperDetails(BaseModel):
    details: dict[str, PaperDetail]
    errors: dict[str, str]
    """job_id -> why its details could not be read."""


def _run(run_id: str, status: str, stop: str | None, error: str | None, spec: RunSpec) -> PaperRun:
    seats = [
        PaperSeat(
            participant_id=p.participant_id, role=p.role, kind=p.kind, model=p.model,
            capabilities=sorted(p.capabilities),
        )
        for p in spec.participants
    ]  # fmt: skip
    return PaperRun(
        run_id=run_id, status=status, stop_reason=stop, error=error,
        spec=PaperSpec(criteria=list(spec.criteria), participants=seats),
    )  # fmt: skip


def _state(spec: RunSpec, ledger: LedgerState) -> PaperState:
    stances = {
        c.criterion_id: {
            pid: PaperStance(
                event_id=ev.event_id, seq=ev.seq, value=ev.value, confidence=ev.confidence
            )
            for pid, ev in ledger.current_stances(c.criterion_id).items()
        }
        for c in spec.criteria
    }
    return PaperState(as_of_seq=ledger.seq, stances=stances, cruxes=ledger.cruxes(spec.criteria))


def _standing(
    form: ReviewForm, sheet: StoredWorksheet, panel_cruxes: list[Crux]
) -> SheetStanding:
    missing = missing_fields(form.fields, sheet.states)
    fields = [
        SheetField(
            field_id=f.field_id, required=f.required,
            confirmed=sheet.states.get(f.field_id, FieldState()).value is not None,
        )
        for f in form.fields
    ]  # fmt: skip
    approval = None if sheet.approval is None else ApprovalView(
        at=sheet.approval.at, counts=sheet.approval.counts,
        current=sheet.approval.digest == digest(sheet.states, sheet.rulings),
    )  # fmt: skip
    cruxes = sorted(
        f"criterion:{c.criterion_id}" if c.kind == "criterion" else f"claim:{c.event_id}"
        for c in panel_cruxes
    )
    return SheetStanding(
        status=sheet_status(missing, sheet.exported_at), missing=missing, fields=fields,
        packet_key=sheet.packet_key, rulings=sheet.rulings, approval=approval, cruxes=cruxes,
    )  # fmt: skip


async def _forms(
    ctx: KernelContext, specs: dict[str, RunSpec]
) -> tuple[dict[str, ReviewForm | None], dict[str, str]]:
    """The review form per run, reading each distinct program once, and why, per run,
    a program could not be read: one bad program leaves the other runs their forms."""
    by_key: dict[str, ReviewForm | None | ProtoNeoError] = {}
    forms: dict[str, ReviewForm | None] = {}
    failed: dict[str, str] = {}
    for run_id, spec in specs.items():
        key = json.dumps(spec.meta.get("program") or spec.meta.get("program_id"), sort_keys=True)
        if key not in by_key:
            try:
                by_key[key] = (await program_for_run(ctx, spec)).review_form
            except ProtoNeoError as cause:
                by_key[key] = cause
        found = by_key[key]
        if isinstance(found, ProtoNeoError):
            failed[run_id] = str(found)
        else:
            forms[run_id] = found
    return forms, failed


async def paper_details(ctx: KernelContext, job_ids: list[str]) -> PaperDetails:
    """Details of each of ``job_ids``; one that cannot be read is named in ``errors``."""
    wanted = list(dict.fromkeys(job_ids))
    jobs = await JobStore(ctx).get_many(wanted)
    errors = {jid: f"no review job {jid!r}" for jid in wanted if jid not in jobs}
    rows = await ctx.store.runs.get_many([j.run_id for j in jobs.values()])
    ledgers = await ctx.runs.ledgers(list(rows.values()))
    sheet_store = WorksheetStore(ctx)
    sheets = await sheet_store.load_many(list(jobs))
    # A job reviewed against a packet takes the packet's key, as the worksheet read does.
    packets = await sheet_store.packet_keys([j.submission_id for j in jobs.values()])
    specs = {rid: ctx.runs.spec(row) for rid, row in rows.items()}
    runs = {
        rid: _run(rid, row.status, row.stop_reason, row.error, specs[rid])
        for rid, row in rows.items()
    }
    forms, failed = await _forms(ctx, specs)
    details: dict[str, PaperDetail] = {}
    for jid, job in jobs.items():
        if job.run_id not in runs:
            errors[jid] = f"run {job.run_id!r} of job {jid!r} not found"
            continue
        if job.run_id in failed:
            errors[jid] = failed[job.run_id]
            continue
        form, spec = forms[job.run_id], specs[job.run_id]
        state = _state(spec, ledgers[job.run_id])
        sheet = sheets.get(jid, StoredWorksheet())
        if sheet.packet_key is None:
            sheet.packet_key = packets.get(job.submission_id)
        details[jid] = PaperDetail(
            run=runs[job.run_id], state=state,
            worksheet=None if form is None else _standing(form, sheet, state.cruxes),
        )  # fmt: skip
    return PaperDetails(details=details, errors=errors)
