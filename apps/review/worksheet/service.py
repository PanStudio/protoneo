"""The worksheet of one job: reads the panel's work, applies the human's, exports the form.

Panel data is read fresh on every call and never stored. Every change to a field runs
in one store transaction over a freshly read row, so a suggestion landing from the
report writer cannot overwrite a concurrent edit (rule 9).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from apps.review.export.offline_forms import (
    fill_offline_form,
    form_inputs,
    plan_answers,
    submission_key,
)
from apps.review.jobs import JobStore
from apps.review.linklings import parse
from apps.review.orchestrate import program_for_run
from apps.review.programs import FormField, ReviewForm, ReviewJob
from apps.review.reports.reviewer_report import REVIEWER_REPORT
from apps.review.worksheet.document import document_stem, review_markdown
from apps.review.worksheet.model import (
    CitationView,
    FieldState,
    FieldUpdate,
    FieldView,
    FormBlockView,
    Panel,
    StoredWorksheet,
    Suggestion,
    WorksheetView,
    apply_update,
    missing_fields,
    panel_position,
    status_of,
)
from apps.review.worksheet.revise import SectionReviser
from apps.review.worksheet.store import WorksheetStore
from protoneo.sdk import Conflict, KernelContext, NotFound, RunRecord, ValidationFailed, now_iso


@dataclass(frozen=True)
class _PanelWork:
    form: ReviewForm
    drafts: dict[str, str]
    positions: dict[str, Panel]
    citations: dict[str, list[CitationView]]


def _citations(record: RunRecord, section: Any) -> list[CitationView]:
    """A section's span evidence. A citation of a ledger event stands for that event's spans."""
    events = {e.event_id: e for e in record.ledger.events}
    out: list[CitationView] = []
    for c in section.citations:
        if c.span_id:
            out.append(CitationView(span_id=c.span_id, quote=c.quote, verification=c.status))
        elif c.event_id in events:
            out += [
                CitationView(span_id=e.span_id, quote=e.quote, verification=e.status)
                for e in events[c.event_id].citations if e.span_id
            ]  # fmt: skip
    return out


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
                                     sheet.exported_at)  # fmt: skip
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

    async def export(self, job_id: str) -> tuple[str, str]:
        """``(filename, text)`` of the filled form. Refuses until every required field is
        the human's; only values the human owns are written."""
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
        if sheet.form_text is None or sheet.packet_key is None:
            raise Conflict("give the venue's offline review file first")
        answers = {
            k: s.value for k, s in sheet.states.items()
            if s.value is not None and (isinstance(s.value, bool) or s.value.strip())
        }  # fmt: skip
        filled = await fill_offline_form(
            self._ctx, job.run_id, sheet.form_text, human={"all": answers},
            submission=sheet.packet_key, human_only=True,
        )  # fmt: skip
        async with self._ctx.store.tx() as tx:
            current = await self._store.load(job_id, tx)
            current.exported_at = current.exported_at or now_iso()
            current.status = "exported"
            await self._store.save(tx, job_id, current)
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", filled.submission)[:80]
        return f"{safe}_offline_review.txt", filled.text

    async def document(self, job_id: str) -> tuple[str, str]:
        """``(file stem, Markdown)`` of the reviewer's own answers, at any stage."""
        job = await self._jobs.get(job_id)
        view = self._render(job, await self._panel(job), await self._sheet(job))
        title = (await self._jobs.submission(job.submission_id)).title or "Untitled paper"
        text = review_markdown(title, view.fields, when=now_iso()[:10])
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
        self._reviser.schedule(
            job.job_id, job.run_id, field_id, target.ref, note, current, self._save_suggestion
        )
        return self._render(job, panel, sheet)

    async def _save_suggestion(self, job_id: str, field_id: str, found: Suggestion) -> None:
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
        inputs = await form_inputs(self._ctx, job.run_id)
        report = await self._ctx.reports.latest(job.run_id, REVIEWER_REPORT)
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
        return _PanelWork(
            form=inputs.form, drafts=drafts, positions=positions, citations=citations
        )  # fmt: skip

    def _field(self, form: ReviewForm, field_id: str) -> FormField:
        for f in form.fields:
            if f.field_id == field_id:
                return f
        raise NotFound(f"no field {field_id!r} on this form")

    def _render(self, job: ReviewJob, panel: _PanelWork, sheet: StoredWorksheet) -> WorksheetView:
        fields = [self._field_view(job, f, panel, sheet) for f in panel.form.fields]
        missing = missing_fields(panel.form.fields, sheet.states)
        return WorksheetView(
            status=status_of(missing, sheet.exported_at), packet_key=sheet.packet_key,
            fields=fields, missing=missing,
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
        return FieldView(
            field_id=f.field_id, question=f.question, instructions=f.instructions, kind=f.kind,
            required=f.required, options=list(f.options), value=value, origin=origin,
            confirmed=confirmed, panel_value=panel_value, panel_spread=position.spread,
            panel_label=position.label, citations=panel.citations.get(f.field_id, []),
            suggestion=state.suggestion, revising=self._reviser.revising(job.job_id, f.field_id),
            revise_error=self._reviser.error(job.job_id, f.field_id),
        )  # fmt: skip
