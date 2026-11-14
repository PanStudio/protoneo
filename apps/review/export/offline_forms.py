"""Offline review forms: answer a venue's form from a review run and write it into the file.

Ratings come from the kernel's ledger decisions (rule 7) and text from the reviewer report,
including any section a human edited. Reviewer-only questions such as expertise and
confidence come from the human. A human answer overrides the panel's on any field
(rule 9), and every answer records where it came from. A required field without an
answer blocks the export, and the error names each one.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Literal

from apps.review.linklings import Fill, LinklingsError, annotate, fill, resolve_option
from apps.review.orchestrate import program_for_run
from apps.review.programs import FormField, Program, ReviewForm
from apps.review.reports.author_report import WRITER_ROLE
from apps.review.reports.reviewer_report import REVIEWER_REPORT
from protoneo.sdk import KernelContext, Report, RunRecord, ValidationFailed, strip_markers

__all__ = [
    "FieldPlan",
    "FormAnswer",
    "FormInputs",
    "MissingFields",
    "OfflineForm",
    "fill_offline_form",
    "form_answers",
    "form_inputs",
    "human_answers_for",
    "inputs_of",
    "plan_answers",
    "submission_key",
]

Origin = Literal["ledger", "report", "human"]


class MissingFields(ValidationFailed):
    """Required form fields have no answer. ``fields`` names each one."""

    def __init__(self, submission: str, fields: list[FormField]) -> None:
        self.fields = [f"{f.question} ({f.field_id})" for f in fields]
        super().__init__(
            f"the form for {submission} is missing required answers: {', '.join(self.fields)}. "
            "Answer them (--answers on the command line), or edit the reviewer report.",
            errors=[f"answers.{f.field_id}: required answer missing" for f in fields],
        )


@dataclass(frozen=True)
class FormAnswer:
    field_id: str
    question: str
    kind: Literal["choice", "text", "confirm"]
    value: str | bool
    origin: Origin


@dataclass(frozen=True)
class OfflineForm:
    run_id: str
    submission: str
    text: str
    answers: list[FormAnswer]


@dataclass(frozen=True)
class FieldPlan:
    field: FormField
    answer: FormAnswer | None
    """None when nobody has answered the field yet."""


@dataclass(frozen=True)
class FormInputs:
    """What a run contributes to its venue form: the panel's decisions, the finished
    sections of its reviewer report, and the models that produced them."""

    program_id: str
    form: ReviewForm
    decisions: dict[str, Any]
    sections: dict[str, str]
    models: list[str]
    meta: dict[str, Any]


def plan_answers(
    form: ReviewForm,
    *,
    decisions: Mapping[str, Any],
    sections: Mapping[str, str],
    human: Mapping[str, Any],
) -> list[FieldPlan]:
    """Each field in form order with its answer, a human answer first (rule 9)."""
    return [FieldPlan(f, _human(f, human) or _machine(f, decisions, sections)) for f in form.fields]


def form_answers(
    form: ReviewForm,
    submission: str,
    *,
    decisions: Mapping[str, Any],
    sections: Mapping[str, str],
    human: Mapping[str, Any],
) -> list[FormAnswer]:
    """One answer per answerable field. Raises ``MissingFields`` for unanswered required ones."""
    plans = plan_answers(form, decisions=decisions, sections=sections, human=human)
    missing = [p.field for p in plans if p.answer is None and p.field.required]
    if missing:
        raise MissingFields(submission, missing)
    return [p.answer for p in plans if p.answer is not None]


def human_answers_for(answers: Mapping[str, Any], submission: str) -> dict[str, Any]:
    """The human answers for ``submission``: the ``all`` entry overlaid by the submission's own."""
    shared = answers.get("all") or {}
    own = next((v for k, v in answers.items() if k.lower() == submission.lower()), None) or {}
    return {**shared, **own}


def submission_key(meta: Mapping[str, Any]) -> str:
    """The form's submission ID for a run: the input file name without its extension."""
    name = meta.get("submission") or meta.get("input")
    if not name:
        raise ValidationFailed("the run records no input file; pass --submission")
    return Path(str(name)).stem


_BOLD = re.compile(r"\*\*([^*\n]+)\*\*")


def plain_text(body_md: str) -> str:
    """A report section as the venue's plain-text field takes it: no span or event
    markers, which mean nothing outside ProtoNeo, and no bold markup."""
    return _BOLD.sub(r"\1", strip_markers(body_md))


async def form_inputs(ctx: KernelContext, run_id: str) -> FormInputs:
    """The decisions, reviewer report sections and models of ``run_id`` for its form."""
    record = await ctx.runs.record(run_id)
    program = await program_for_run(ctx, record.spec)
    report = await ctx.reports.latest(run_id, REVIEWER_REPORT)
    return inputs_of(ctx, record, program, report)


def inputs_of(
    ctx: KernelContext, record: RunRecord, program: Program, report: Report | None
) -> FormInputs:
    """``form_inputs`` from the run's record, program and reviewer report already read."""
    if program.review_form is None:
        raise ValidationFailed(f"program {program.program_id!r} has no review form to fill")
    sections = {} if report is None else {
        s.section_id: plain_text(s.body_md)
        for s in report.sections if s.status in ("done", "edited")
    }  # fmt: skip
    models = sorted({p.model for p in record.spec.participants if p.model})
    if report is not None and ctx.lineup is not None:
        models.append(ctx.lineup.resolve(WRITER_ROLE).route)
    return FormInputs(
        program_id=program.program_id, form=program.review_form,
        decisions={cid: ev.value for cid, ev in record.decisions.items()},
        sections=sections, models=models, meta=dict(record.spec.meta),
    )  # fmt: skip


async def fill_offline_form(
    ctx: KernelContext,
    run_id: str,
    form_text: str,
    *,
    human: Mapping[str, Any],
    submission: str | None = None,
    human_only: bool = False,
) -> OfflineForm:
    """``form_text`` with ``run_id``'s answers written into its submission's block.
    ``human_only`` writes nothing but the human's answers and leaves out the provenance
    comments: the venue form the reviewer signs carries only their own words (D-37)."""
    inputs = await form_inputs(ctx, run_id)
    key = submission or submission_key(inputs.meta)
    answers = form_answers(
        inputs.form, key,
        decisions={} if human_only else inputs.decisions,
        sections={} if human_only else inputs.sections,
        human=human_answers_for(human, key),
    )  # fmt: skip
    fills = [Fill(a.question, a.kind, a.value) for a in answers]
    notes = [] if human_only else _provenance(run_id, inputs.program_id, inputs.models, answers)
    try:
        text = fill(form_text, key, fills)
        if not human_only:
            text = annotate(text, key, notes, tag=TAG)
    except LinklingsError as exc:
        raise ValidationFailed(f"cannot fill the form for {key}: {exc}") from exc
    return OfflineForm(run_id=run_id, submission=key, text=text, answers=answers)


TAG = "ProtoNeo"


def _provenance(
    run_id: str, program_id: str, models: list[str], answers: list[FormAnswer]
) -> list[str]:
    """Comment lines for the top of the block. Linklings ignores ``//`` lines on upload."""
    origins = ", ".join(f"{a.field_id}={a.origin}" for a in answers)
    return [
        f"// {TAG} draft {date.today().isoformat()}: run {run_id}, program {program_id}",
        f"// {TAG} models: {', '.join(models)}",
        f"// {TAG} answers from: {origins}",
        f"// {TAG}: advisory draft; the reviewer of record checks every answer before upload.",
    ]


def _human(f: FormField, human: Mapping[str, Any]) -> FormAnswer | None:
    raw = human.get(f.field_id, human.get(f.question))
    if raw is None:
        return None
    if f.kind == "choice":
        try:
            value: str | bool = resolve_option(f.options, str(raw))
        except LinklingsError as exc:
            raise ValidationFailed(f"answer for {f.question!r}: {exc}") from exc
    elif f.kind == "confirm":
        value = raw if isinstance(raw, bool) else str(raw).strip().lower() in ("yes", "true", "1")
    else:
        value = str(raw)
    return FormAnswer(f.field_id, f.question, f.kind, value, "human")


def _machine(
    f: FormField, decisions: Mapping[str, Any], sections: Mapping[str, str]
) -> FormAnswer | None:
    if f.source == "criterion" and f.kind == "choice" and f.ref is not None:
        decided = decisions.get(f.ref)
        if decided is None:
            return None
        for option, value in zip(f.options, f.values, strict=True):
            if _same(value, decided):
                return FormAnswer(f.field_id, f.question, f.kind, option, "ledger")
        raise ValidationFailed(
            f"decision {decided!r} for {f.ref!r} matches no option of {f.question!r}"
        )
    if f.source == "section" and f.ref is not None:
        text = sections.get(f.ref, "").strip()
        return FormAnswer(f.field_id, f.question, f.kind, text, "report") if text else None
    return None


def _same(option_value: Any, decided: Any) -> bool:
    if isinstance(option_value, bool) or isinstance(decided, bool):
        return option_value is decided or str(option_value).lower() == str(decided).lower()
    if isinstance(option_value, int | float) and isinstance(decided, int | float):
        return float(option_value) == float(decided)
    return str(option_value).strip().casefold() == str(decided).strip().casefold()
