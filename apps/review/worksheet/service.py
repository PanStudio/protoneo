"""The worksheet of one job: reads the panel's work, applies the human's, exports the form.

Panel data is read fresh on every call and never stored. Every change to a field runs
in one store transaction over a freshly read row, so a suggestion landing from the
report writer cannot overwrite a concurrent edit (rule 9).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from apps.review.audit import unresolved
from apps.review.export.offline_forms import (
    fill_offline_form,
    form_inputs,
    inputs_of,
    plan_answers,
    submission_key,
)
from apps.review.jobs import JobStore
from apps.review.judge import judgments
from apps.review.linklings import annotate, parse
from apps.review.orchestrate import program_for_run
from apps.review.programs import FormField, ReviewForm, ReviewJob
from apps.review.reports.reviewer_report import REVIEWER_REPORT
from apps.review.worksheet.document import document_stem, review_markdown
from apps.review.worksheet.model import (
    Answer,
    Approval,
    ApprovalView,
    CitationView,
    ExportView,
    FieldState,
    FieldUpdate,
    FieldView,
    FormBlockView,
    Panel,
    Ruling,
    RulingUpdate,
    StoredWorksheet,
    Suggestion,
    WorksheetView,
    apply_update,
    missing_fields,
    panel_position,
    status_of,
    suggestion_stale,
    text_sha,
)
from apps.review.worksheet.revise import SectionReviser, reviewer_context
from apps.review.worksheet.signoff import (
    VerifyItem,
    counts,
    digest,
    export_current,
    export_digest,
    signed_as_it_stands,
    snapshot_id,
    verify_items,
)
from apps.review.worksheet.store import WorksheetStore
from protoneo.sdk import Conflict, KernelContext, NotFound, RunRecord, ValidationFailed, now_iso


@dataclass(frozen=True)
class _PanelWork:
    form: ReviewForm
    drafts: dict[str, str]
    positions: dict[str, Panel]
    citations: dict[str, list[CitationView]]
    events: dict[str, Any]
    cruxes: set[str]
    """Open crux ids: ``criterion:<criterion_id>`` or ``claim:<event_id>``."""


SNAPSHOT = "Review snapshot"
"""The one comment line an exported venue file carries: the snapshot its answers are."""

_SIDES = {"criterion": {"higher", "lower", "neither"}, "claim": {"holds", "falls", "neither"}}


def _citations(record: RunRecord, section: Any) -> list[CitationView]:
    """A section's span evidence. A citation of a ledger event stands for that event's spans."""
    events = {e.event_id: e for e in record.ledger.events}
    out: list[CitationView] = []
    for c in section.citations:
        if c.span_id:
            out.append(CitationView(span_id=c.span_id, quote=c.quote, verification=c.status))
        elif c.event_id in events:
            out += [
                CitationView(span_id=e.span_id, quote=e.quote, verification=e.status,
                             event_id=c.event_id)
                for e in events[c.event_id].citations if e.span_id
            ]  # fmt: skip
    return out


def _local_minute(at: str) -> str:
    """A stored UTC time on the reviewer's clock, to the minute, as the page says it."""
    return datetime.fromisoformat(at).astimezone().strftime("%Y-%m-%d %H:%M")


def _norm(text: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _match_block(blocks: list[FormBlockView], meta: dict[str, Any], title: str) -> str | None:
    """The block this job fills: the file name the run records, else a unique title match,
    else the only block. None sends the choice to the reviewer."""
    keys = {b.submission.lower(): b.submission for b in blocks}
    try:
        recorded = submission_key(meta).lower()
    except ValidationFailed:
        recorded = ""
    if recorded in keys:
        return keys[recorded]
    wanted = _norm(title)
    by_title = [b.submission for b in blocks if wanted and _norm(b.title) == wanted]
    if len(by_title) == 1:
        return by_title[0]
    return blocks[0].submission if len(blocks) == 1 else None


def _require_answers(fields: list[FormField], states: dict[str, FieldState]) -> None:
    """Refuse to sign while a required answer is not the reviewer's."""
    missing = missing_fields(fields, states)
    if missing:
        raise ValidationFailed(
            f"{len(missing)} required answer(s) are not yours yet",
            errors=[f"fields.{m}: not confirmed by the reviewer" for m in missing],
        )


class Worksheets:
    def __init__(self, ctx: KernelContext, reviser: SectionReviser) -> None:
        self._ctx = ctx
        self._reviser = reviser
        self._store = WorksheetStore(ctx)
        self._jobs = JobStore(ctx)

    async def view(self, job_id: str) -> WorksheetView:
        job = await self._jobs.get(job_id)
        return self._render(job, await self._panel(job), await self._sheet(job))

    async def update(self, job_id: str, field_id: str, body: FieldUpdate) -> WorksheetView:
        job = await self._jobs.get(job_id)
        panel = await self._panel(job)
        target = self._field(panel.form, field_id)
        async with self._ctx.store.tx() as tx:
            sheet = await self._store.load(job_id, tx)
            sheet.states[field_id] = apply_update(
                target, sheet.states.get(field_id, FieldState()), panel.drafts.get(field_id),
                body, sent=body.model_fields_set,
            )  # fmt: skip
            sheet.status = status_of(missing_fields(panel.form.fields, sheet.states),
                                     export_current(sheet))  # fmt: skip
            await self._store.save(tx, job_id, sheet)
        return self._render(job, panel, await self._sheet(job))

    async def set_form(
        self, job_id: str, form_text: str, submission: str | None
    ) -> WorksheetView:
        """Keep the venue's offline file for a job without a packet. A file with several
        blocks and no clear match comes back with ``blocks`` for the reviewer to pick."""
        job = await self._jobs.get(job_id)
        blocks = [FormBlockView(submission=b.submission, title=b.title)
                  for b in parse(form_text) if b.submission]  # fmt: skip
        if not blocks:
            raise ValidationFailed("the file has no review block; is it the offline review file?")
        if submission is not None and submission not in {b.submission for b in blocks}:
            raise ValidationFailed(f"the file has no block for {submission!r}")
        inputs = await form_inputs(self._ctx, job.run_id)
        title = (await self._jobs.submission(job.submission_id)).title
        key = submission or _match_block(blocks, inputs.meta, title)
        panel = await self._panel(job)
        if key is None:
            shown = self._render(job, panel, await self._sheet(job))
            return shown.model_copy(update={"blocks": blocks})
        async with self._ctx.store.tx() as tx:
            sheet = await self._store.load(job_id, tx)
            sheet.form_text, sheet.packet_key = form_text, key
            await self._store.save(tx, job_id, sheet)
        return self._render(job, panel, await self._sheet(job))

    async def answers(self, job_id: str) -> dict[str, Answer]:
        """The answers the reviewer owns, by field id: the only ones a venue file carries."""
        return _owned((await self._store.load(job_id)).states)

    async def export(
        self, job_id: str, form_text: str | None = None, submission: str | None = None
    ) -> tuple[str, str]:
        """``(filename, text)`` of the filled form: the stored offline file, or ``form_text``
        with its block ``submission``. Refuses until every required field is the human's;
        only values the human owns are written (D-37). The export keeps the digest of
        what it wrote, so a later change shows the file as stale."""
        job = await self._jobs.get(job_id)
        panel = await self._panel(job)
        sheet = await self._sheet(job)
        missing = missing_fields(panel.form.fields, sheet.states)
        if missing:
            names = {f.field_id: f.question for f in panel.form.fields}
            raise ValidationFailed(
                "these fields are not yours yet: "
                + ", ".join(f"{names[m]} ({m})" for m in missing),
                errors=[f"fields.{m}: not confirmed by the reviewer" for m in missing],
            )
        text, key = await self._venue_file(job, sheet, form_text, submission)
        snapshot = export_digest(sheet.states, sheet.rulings)
        filled = await fill_offline_form(
            self._ctx, job.run_id, text, human={"all": _owned(sheet.states)},
            submission=key, human_only=True,
        )  # fmt: skip
        stamped = annotate(filled.text, filled.submission,
                           [f"// {SNAPSHOT} {snapshot_id(snapshot)}"], tag=SNAPSHOT)  # fmt: skip
        async with self._ctx.store.tx() as tx:
            current = await self._store.load(job_id, tx)
            current.exported_at, current.exported_digest = now_iso(), snapshot
            current.status = status_of(missing_fields(panel.form.fields, current.states),
                                       export_current(current))  # fmt: skip
            await self._store.save(tx, job_id, current)
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", filled.submission)[:80]
        return f"{safe}_offline_review.txt", stamped

    async def _venue_file(
        self, job: ReviewJob, sheet: StoredWorksheet, form_text: str | None, submission: str | None
    ) -> tuple[str, str]:
        """The offline file and block an export fills: the one given, else the stored one."""
        if form_text is None:
            if sheet.form_text is None or sheet.packet_key is None:
                raise Conflict("give the venue's offline review file first")
            return sheet.form_text, sheet.packet_key
        if submission is None:
            blocks = [FormBlockView(submission=b.submission, title=b.title)
                      for b in parse(form_text) if b.submission]  # fmt: skip
            inputs = await form_inputs(self._ctx, job.run_id)
            title = (await self._jobs.submission(job.submission_id)).title
            submission = _match_block(blocks, inputs.meta, title)
        if submission is None:
            raise ValidationFailed(
                "pick the block of the offline file this review fills",
                errors=["submission: required when the file has several blocks"],
            )
        return form_text, submission

    async def rule(self, job_id: str, crux_id: str, body: RulingUpdate) -> WorksheetView:
        """Record the reviewer's call on an open crux. A ruling on a split score may carry
        the rating it sets, which lands on that criterion's field in the same write."""
        job = await self._jobs.get(job_id)
        panel = await self._panel(job)
        if body.side is not None and crux_id not in panel.cruxes:
            raise NotFound(f"no open crux {crux_id!r} on this review")
        kind, _, ref = crux_id.partition(":")
        if body.side is not None and body.side not in _SIDES[kind]:
            raise ValidationFailed(f"a {kind} crux takes one of {sorted(_SIDES[kind])}")
        rated = [f for f in panel.form.fields if f.source == "criterion" and f.ref == ref]
        target = rated[0] if kind == "criterion" and rated else None
        if body.value is not None and (target is None or body.side is None):
            raise ValidationFailed("only a ruling on a rated criterion sets a rating")
        async with self._ctx.store.tx() as tx:
            sheet = await self._store.load(job_id, tx)
            if body.side is None:
                sheet.rulings.pop(crux_id, None)
            else:
                note = body.note.strip()
                sheet.rulings[crux_id] = Ruling(side=body.side, note=note, at=now_iso())
            if target is not None and body.value is not None:
                sheet.states[target.field_id] = apply_update(
                    target, sheet.states.get(target.field_id, FieldState()), None,
                    FieldUpdate(value=body.value), sent={"value"},
                )  # fmt: skip
                sheet.status = status_of(missing_fields(panel.form.fields, sheet.states),
                                         export_current(sheet))  # fmt: skip
            await self._store.save(tx, job_id, sheet)
        return self._render(job, panel, await self._sheet(job))

    async def check(self, job_id: str, item_id: str, done: bool) -> WorksheetView:
        """Mark one verify-yourself item as checked by the reviewer, or not."""
        job = await self._jobs.get(job_id)
        panel = await self._panel(job)
        async with self._ctx.store.tx() as tx:
            sheet = await self._store.load(job_id, tx)
            if done:
                sheet.checked[item_id] = sheet.checked.get(item_id) or now_iso()
            else:
                sheet.checked.pop(item_id, None)
            await self._store.save(tx, job_id, sheet)
        return self._render(job, panel, await self._sheet(job))

    async def verify(self, job_id: str) -> list[VerifyItem]:
        job = await self._jobs.get(job_id)
        return await self._verify(job, await self._panel(job), await self._sheet(job))

    async def approve(self, job_id: str) -> WorksheetView:
        """Sign the review as it stands. Refuses while a required answer is not the
        reviewer's; open hints and unchecked items are the reviewer's call, not blocks."""
        job = await self._jobs.get(job_id)
        panel = await self._panel(job)
        sheet = await self._sheet(job)
        _require_answers(panel.form.fields, sheet.states)
        items = await self._verify(job, panel, sheet)
        async with self._ctx.store.tx() as tx:
            current = await self._store.load(job_id, tx)
            # An answer cleared while the list was checked is not signed as current.
            _require_answers(panel.form.fields, current.states)
            current.approval = Approval(
                at=now_iso(), digest=digest(current.states, current.rulings, current.checked),
                counts=counts(panel.form.fields, current.states, panel.drafts, current.rulings,
                              items, current.checked),
            )  # fmt: skip
            await self._store.save(tx, job_id, current)
        return self._render(job, panel, await self._sheet(job))

    async def _verify(
        self, job: ReviewJob, panel: _PanelWork, sheet: StoredWorksheet
    ) -> list[VerifyItem]:
        source_ids = (await self._jobs.submission(job.submission_id)).source_ids
        spans = await self._ctx.sources.spans(source_ids[0]) if source_ids else []
        answers: dict[str, str] = {}
        for f in panel.form.fields:
            if f.kind != "text":
                continue
            own = sheet.states.get(f.field_id, FieldState()).value
            text = own if isinstance(own, str) else panel.drafts.get(f.field_id)
            if text and text.strip():
                answers[f.field_id] = text
        return verify_items(citations=panel.citations, answers=answers, events=panel.events,
                            spans=spans, audit=await self._open_audit(job))  # fmt: skip

    async def _open_audit(self, job: ReviewJob) -> list[Any]:
        """The audit's unresolved major findings, when it read the draft the worksheet shows."""
        audit = (await judgments(self._ctx, job.run_id)).get(REVIEWER_REPORT)
        latest = await self._ctx.reports.latest(job.run_id, REVIEWER_REPORT)
        if audit is None or latest is None or audit.report_id != latest.report_id:
            return []
        return list(unresolved(audit))

    async def document(self, job_id: str) -> tuple[str, str]:
        """``(file stem, Markdown)`` of the reviewer's own answers, at any stage."""
        job = await self._jobs.get(job_id)
        view = self._render(job, await self._panel(job), await self._sheet(job))
        title = (await self._jobs.submission(job.submission_id)).title or "Untitled paper"
        # The server runs on the reviewer's machine: its day is theirs, as the signed review's.
        signed = view.approval
        sheet = await self._store.load(job_id)
        text = review_markdown(
            title, view.fields, when=date.today().isoformat(),
            signed=_local_minute(signed.at) if signed else None,
            current=bool(signed and signed.current),
            snapshot=snapshot_id(export_digest(sheet.states, sheet.rulings)),
        )  # fmt: skip
        return document_stem(title, job_id), text

    async def revise(self, job_id: str, field_id: str, note: str) -> WorksheetView:
        job = await self._jobs.get(job_id)
        panel = await self._panel(job)
        target = self._field(panel.form, field_id)
        if target.kind != "text" or target.source != "section" or target.ref is None:
            raise ValidationFailed(f"{target.question!r} is not a section the panel wrote")
        if field_id not in panel.drafts:
            raise Conflict(f"{target.question!r} has no panel draft to revise yet")
        sheet = await self._sheet(job)
        state = sheet.states.get(field_id, FieldState())
        current = str(state.value) if state.value is not None else panel.drafts[field_id]
        base = text_sha(current)

        async def save(job_id: str, field_id: str, found: Suggestion) -> None:
            based = found.model_copy(update={"base_sha": base})
            await self._save_suggestion(job_id, field_id, based)

        self._reviser.schedule(
            job.job_id, job.run_id, field_id, target.ref, note, current, save,
            reviewer_context(panel.form, sheet, panel.events),
        )
        return self._render(job, panel, sheet)

    async def _save_suggestion(self, job_id: str, field_id: str, found: Suggestion) -> None:
        """Lands beside the field's text, never in it; a stale one is shown as stale."""
        async with self._ctx.store.tx() as tx:
            sheet = await self._store.load(job_id, tx)
            state = sheet.states.get(field_id, FieldState())
            sheet.states[field_id] = state.model_copy(update={"suggestion": found})
            await self._store.save(tx, job_id, sheet)

    # Reading

    async def _sheet(self, job: ReviewJob) -> StoredWorksheet:
        sheet = await self._store.load(job.job_id)
        if sheet.packet_key is None:
            packet = await self._store.packet(job.submission_id)
            if packet is not None:
                sheet.packet_key, sheet.form_text = packet
        return sheet

    async def _panel(self, job: ReviewJob) -> _PanelWork:
        record = await self._ctx.runs.record(job.run_id)
        program = await program_for_run(self._ctx, record.spec)
        if program.review_form is None:
            raise Conflict(f"program {program.program_id!r} has no review form")
        report = await self._ctx.reports.latest(job.run_id, REVIEWER_REPORT)
        inputs = inputs_of(self._ctx, record, program, report)
        by_section = {} if report is None else {s.section_id: s for s in report.sections}
        decisions = record.decisions
        criteria = {c.criterion_id: c for c in record.spec.criteria}
        plans = plan_answers(inputs.form, decisions=inputs.decisions, sections=inputs.sections,
                             human={})  # fmt: skip
        drafts: dict[str, str] = {}
        citations: dict[str, list[CitationView]] = {}
        positions: dict[str, Panel] = {}
        for plan in plans:
            f = plan.field
            if f.source == "section" and f.ref in by_section:
                citations[f.field_id] = _citations(record, by_section[f.ref])
            if f.kind == "text" and plan.answer is not None:
                drafts[f.field_id] = str(plan.answer.value)
            if f.ref in decisions and f.source == "criterion":
                event = decisions[f.ref]
                decided = plan.answer.value if plan.answer is not None else None
                positions[f.field_id] = panel_position(
                    f, decided=decided, stances=event.ext.get("distribution", {}),
                    ordered=criteria[f.ref].scale.ordered,
                )  # fmt: skip
        cruxes = {
            f"criterion:{c.criterion_id}" if c.kind == "criterion" else f"claim:{c.event_id}"
            for c in record.ledger.cruxes(record.spec.criteria)
        }
        return _PanelWork(
            form=inputs.form, drafts=drafts, positions=positions, citations=citations,
            events={e.event_id: e for e in record.ledger.events}, cruxes=cruxes,
        )  # fmt: skip

    def _field(self, form: ReviewForm, field_id: str) -> FormField:
        for f in form.fields:
            if f.field_id == field_id:
                return f
        raise NotFound(f"no field {field_id!r} on this form")

    def _render(self, job: ReviewJob, panel: _PanelWork, sheet: StoredWorksheet) -> WorksheetView:
        fields = [self._field_view(job, f, panel, sheet) for f in panel.form.fields]
        missing = missing_fields(panel.form.fields, sheet.states)
        approval = None if sheet.approval is None else ApprovalView(
            at=sheet.approval.at, counts=sheet.approval.counts,
            current=signed_as_it_stands(sheet.approval, sheet.states, sheet.rulings, sheet.checked),
        )  # fmt: skip
        exported = export_current(sheet)
        export = None if sheet.exported_at is None or sheet.exported_digest is None else ExportView(
            at=sheet.exported_at, snapshot=snapshot_id(sheet.exported_digest), current=exported
        )  # fmt: skip
        # ``_sheet`` filled in the submission's packet, so no key means no venue form.
        through = approval is not None and approval.current and sheet.packet_key is None
        return WorksheetView(
            status=status_of(missing, exported, signed_through=through),
            packet_key=sheet.packet_key,
            fields=fields, missing=missing, rulings=sheet.rulings, checked=sorted(sheet.checked),
            approval=approval, export=export, cruxes=sorted(panel.cruxes),
        )  # fmt: skip

    def _field_view(
        self, job: ReviewJob, f: FormField, panel: _PanelWork, sheet: StoredWorksheet
    ) -> FieldView:
        state = sheet.states.get(f.field_id, FieldState())
        draft = panel.drafts.get(f.field_id)
        value, origin = state.value, state.origin
        confirmed = value is not None
        if value is None and draft is not None:
            value, origin = draft, "panel"
        position = panel.positions.get(f.field_id, Panel())
        panel_value = position.value if draft is None else draft
        found = state.suggestion
        if found is not None:
            found = found.model_copy(update={"stale": suggestion_stale(state, draft)})
        return FieldView(
            field_id=f.field_id, question=f.question, instructions=f.instructions, kind=f.kind,
            required=f.required, options=list(f.options), value=value, origin=origin,
            confirmed=confirmed, panel_value=panel_value, panel_spread=position.spread,
            panel_label=position.label, citations=panel.citations.get(f.field_id, []),
            suggestion=found, revising=self._reviser.revising(job.job_id, f.field_id),
            revise_error=self._reviser.error(job.job_id, f.field_id),
            draft_sha=text_sha(draft) if draft is not None else None,
            criterion_id=f.ref if f.source == "criterion" else None, seats=position.seats,
        )  # fmt: skip


def _owned(states: dict[str, FieldState]) -> dict[str, Answer]:
    return {
        k: s.value for k, s in states.items()
        if s.value is not None and (isinstance(s.value, bool) or s.value.strip())
    }  # fmt: skip
