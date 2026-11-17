"""The judge phase: a model outside the panel audits a finished reviewer report.

It runs after the report when the lineup lists ``judge`` in ``phase_order`` and binds a
``judge`` role. The judge reads the source and the review as the venue receives it, the
ratings and the prose without evidence lists, and returns scores and findings. Each
finding's review excerpt is matched against the review and its source quote against the
cited span, so a finding the judge could not ground is marked ungrounded rather than
trusted. The audit is one turn of the run (phase ``judge``), stored with its prompt and
usage like any other, and a ``report_judged`` event announces it.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ValidationError

from apps.review.judge_prompt import (
    COMMITTEE,
    FORM,
    SCORES,
    STRENGTHS_ONLY,
    SYSTEM,
    TASK,
    TYPES,
    VERDICT,
)
from apps.review.pinned import run_lineup
from apps.review.policy.contracts import merit_criterion
from apps.review.reports.author_report import WRITER_ROLE
from apps.review.reports.reviewer_report import strengths_only
from protoneo.sdk import (
    ChatMessage,
    Criterion,
    JsonSchemaFormat,
    KernelContext,
    Lineup,
    LLMRequest,
    LLMResult,
    ModelBinding,
    Report,
    RunRecord,
    Span,
    SpanLookup,
    TurnKind,
    TurnRow,
    ValidationFailed,
    now_iso,
    render_source,
    strip_markers,
    verify_quote,
)

__all__ = [
    "Disposition",
    "JUDGED",
    "JUDGE_PHASE",
    "JUDGE_ROLE",
    "JudgeFinding",
    "JudgeVerdict",
    "Judgment",
    "judge_enabled",
    "judge_report",
    "form_text",
    "judgments",
    "review_text",
]

if TYPE_CHECKING:
    from apps.review.programs import ReviewForm

log = logging.getLogger(__name__)

JUDGE_ROLE = "judge"
JUDGE_PHASE = "judge"
JUDGE_ID = "p_judge"
JUDGED = "report_judged"
MAX_FINDINGS = 12
MAX_ATTEMPTS = 2
_TEXT_FIELDS = ("section", "review_excerpt", "type", "span", "source_quote", "explanation")
QuoteCheck = Literal["verified", "unverified", "missing_span", "none"]


class JudgeFinding(BaseModel):
    section: str
    review_excerpt: str
    type: str
    severity: Literal["major", "minor"]
    span: str
    source_quote: str
    explanation: str
    excerpt_found: bool | None
    """Whether the excerpt occurs in the review; None for a missed issue without one."""
    quote_status: QuoteCheck
    grounded: bool
    """The excerpt is in the review and any source quote is in its span."""


class Disposition(BaseModel):
    """What became of one finding. ``corrected``: a targeted repair removed it and the
    recheck did not raise it again. ``accepted``: it stands with the residual ``note``
    states. ``rejected``: its own evidence failed the check. ``unresolved``: it stands and
    the reviewer decides."""

    finding: int
    """Index into the audit's findings."""
    status: Literal["corrected", "accepted", "rejected", "unresolved"]
    note: str
    section_id: str | None = None


class JudgeVerdict(BaseModel):
    value: bool | int | float | str | None
    """The merit the judge would give from the source alone."""
    agree: bool
    """Whether the judge agrees with the report's merit rating."""
    note: str


class Judgment(BaseModel):
    """One audit of one report revision, as stored on the judge turn."""

    report_id: str
    template_id: str
    revision: int
    status: Literal["completed", "failed"]
    model: str
    self_judged: bool
    """The judge runs on the model that wrote the report."""
    same_family: bool
    """The judge's model family also scored the source or wrote the report."""
    scores: dict[str, int] = {}
    verdict: JudgeVerdict | None = None
    findings: list[JudgeFinding] = []
    error: str | None = None
    created_at: str
    text_sha: str | None = None
    """sha256 of the review text this audit read, so an audit of older text shows as stale."""
    dispositions: list[Disposition] = []
    """What became of each finding: corrected, accepted, rejected or unresolved."""
    repaired_to: int | None = None
    """The report revision a targeted repair of this audit's findings produced."""


def judge_enabled(lineup: Lineup | None) -> bool:
    return (
        lineup is not None and JUDGE_PHASE in lineup.phase_order and (JUDGE_ROLE in lineup.roles())
    )


# Prompt

def _shown(value: Any, label: Any, criterion: Criterion | None) -> str:
    """A rating as the venue reads it: its label, else its value on its scale."""
    if label:
        return str(label)
    if isinstance(value, bool):
        return "yes" if value else "no"
    scale = criterion.scale if criterion is not None else None
    if (
        scale is None
        or scale.min is None
        or scale.max is None
        or not isinstance(value, int | float)
    ):
        return str(value)
    return f"{value:g} on a scale of {scale.min:g} to {scale.max:g}"


def form_text(form: ReviewForm) -> str:
    """The form's questions, what each asks, and who answers it."""
    lines = []
    for f in form.fields:
        ask = " ".join(f.instructions.split()) or f.question
        who = "a rating" if f.kind == "choice" else "a written answer"
        if f.source == "human":
            who = "answered by the reviewer in person; not part of this audit"
        committee = "; for the committee only" if COMMITTEE.search(f"{f.question} {ask}") else ""
        need = "required" if f.required else "optional"
        lines.append(f"- {f.question} ({need}, {who}{committee}): {ask}")
    note = STRENGTHS_ONLY if strengths_only(form) else ""
    return FORM.format(questions="\n".join(lines)) + note


def review_text(report: Report, criteria: Iterable[Criterion] = ()) -> str:
    """The ratings and the written sections, as the venue receives them."""
    lines = ["Ratings:"]
    by_id = {c.criterion_id: c for c in criteria}
    decisions = report.structured.get("decisions")
    for d in decisions.values() if isinstance(decisions, dict) else []:
        if isinstance(d, dict) and d.get("status") == "decided":
            shown = _shown(d.get("value"), d.get("label"), by_id.get(d.get("criterion_id") or ""))
            lines.append(f"- {d.get('title') or d.get('criterion_id')}: {shown}")
    for s in report.sections:
        body = strip_markers(s.body_md).strip()
        if s.status in ("done", "edited") and body:
            lines.append(f"\n## {s.title}\n\n{body}")
    return "\n".join(lines)


def _merit(record: RunRecord) -> Criterion | None:
    """The criterion named for overall merit, when its scale has levels to choose from."""
    return merit_criterion(record.spec.criteria)


def _schema(merit: Criterion | None) -> dict[str, Any]:
    def obj(props: dict[str, Any]) -> dict[str, Any]:
        return {"type": "object", "additionalProperties": False,
                "required": list(props), "properties": props}  # fmt: skip

    text = {"type": "string"}
    finding = obj({
        "section": text, "review_excerpt": text, "type": {"type": "string", "enum": list(TYPES)},
        "severity": {"type": "string", "enum": ["major", "minor"]}, "span": text,
        "source_quote": text, "explanation": text,
    })  # fmt: skip
    props: dict[str, Any] = {
        "scores": obj({k: {"type": "integer", "minimum": 1, "maximum": 5} for k in SCORES}),
        "findings": {"type": "array", "items": finding, "maxItems": MAX_FINDINGS},
    }
    if merit is not None:
        levels = list(merit.scale.levels() or [])
        props["verdict"] = obj(
            {"value": {"enum": levels}, "agree": {"type": "boolean"}, "note": text}
        )
    return obj(props)


# The kernel's marker for a vision model's reading of a figure (protoneo/sources/segment.py).
_DESCRIBED = "[Figure description]"
_WITHHELD = (
    "[Figure: its machine description is withheld; the caption and the text say what it shows]"
)


def _paper(spans: list[Span]) -> list[Span]:
    """The paper as the judge reads it, with each figure's machine description withheld.

    The descriptions misread the picture often enough to mislead the judge: on a Kestrel paper one
    put TCMalloc above Kestrel in a figure where Kestrel leads at every size, and the judge
    raised that as a major finding in three runs."""
    return [
        s.model_copy(update={"text": _WITHHELD}) if s.text.startswith(_DESCRIBED) else s
        for s in spans
    ]


def _prompt(
    record: RunRecord, report: Report, spans: list[Span], venue: str,
    form: ReviewForm | None = None,
) -> list[ChatMessage]:  # fmt: skip
    merit = _merit(record)
    verdict = ""
    if merit is not None:
        levels = ", ".join(
            f"{v} ({label})" if (label := merit.scale.label_for(v)) else str(v)
            for v in merit.scale.levels() or []
        )
        verdict = VERDICT.format(title=merit.title, levels=levels)
    task = TASK.format(
        form=form_text(form) if form is not None else "", verdict=verdict,
        max_findings=MAX_FINDINGS, source=render_source(_paper(spans)),
        review=review_text(report, record.spec.criteria),
    )  # fmt: skip
    return [
        ChatMessage(role="system", content=SYSTEM.format(venue=venue)),
        ChatMessage(role="user", content=task),
    ]


# Checks


def _parse(content: str) -> dict[str, Any]:
    text = content.strip()
    start, end = text.find("{"), text.rfind("}")
    out = json.loads(text[start : end + 1] if start >= 0 and end > start else text)
    if not isinstance(out, dict) or not isinstance(out.get("findings"), list):
        raise ValueError("the judge did not return an object with findings")
    return out


def _verdict(raw: Any) -> JudgeVerdict | None:
    try:
        return JudgeVerdict.model_validate(raw) if isinstance(raw, dict) else None
    except ValidationError:
        return None


def _findings(raw: list[Any], review: str, spans: list[Span]) -> list[JudgeFinding]:
    """Each finding with its excerpt matched against the review, the way quotes are
    matched against spans, and its source quote against the span it names."""
    whole = Span(source_id="review", span_id="review", seq=0, kind="text", text=review)
    lookup = SpanLookup(spans)
    out = []
    for f in raw[:MAX_FINDINGS]:
        if not isinstance(f, dict):
            continue
        item = {k: str(f.get(k) or "").strip() for k in _TEXT_FIELDS}
        excerpt = item["review_excerpt"].strip(" .…\"'")
        found = None if not excerpt and item["type"] == "missed_issue" else (
            bool(excerpt) and verify_quote(excerpt, whole) == "verified"
        )  # fmt: skip
        status: QuoteCheck = "none"
        if item["span"] and item["source_quote"]:
            span = lookup.resolve(item["span"])
            status = "missing_span" if span is None else verify_quote(
                item["source_quote"], span, lookup.neighbors(span)
            )  # fmt: skip
        out.append(JudgeFinding(
            **item, severity="major" if f.get("severity") == "major" else "minor",
            excerpt_found=found, quote_status=status,
            grounded=found is not False and (
                status == "verified" if item["type"] == "missed_issue"
                else status in ("verified", "none")
            ),
        ))  # fmt: skip
    return out


def _overlap(lineup: Lineup, judge: ModelBinding, record: RunRecord) -> tuple[bool, bool]:
    bindings = [lineup.resolve(role) for role in lineup.roles()]
    family = {b.route: b.family for b in bindings}
    writer = lineup.resolve(WRITER_ROLE) if WRITER_ROLE in lineup.roles() else None
    used = {family.get(p.model or "") for p in record.spec.participants}
    if writer is not None:
        used.add(writer.family)
    return (writer is not None and writer.model_key == judge.model_key), judge.family in used


# Run and record


async def judge_report(
    ctx: KernelContext, record: RunRecord, report: Report, spans: list[Span], venue: str,
    form: ReviewForm | None = None,
) -> Judgment:  # fmt: skip
    """Audit ``report`` with the lineup's judge and record the turn, against the questions
    of the venue's ``form`` when it has one. A judge that fails is recorded as a failed
    judgment; it never fails the report."""
    lineup = run_lineup(ctx, record.spec)
    if lineup is None:
        raise ValidationFailed("the judge needs a lineup")
    binding = lineup.resolve(JUDGE_ROLE)
    self_judged, same_family = _overlap(lineup, binding, record)
    run_id = record.run.run_id
    turn_id = "t_" + hashlib.sha256(f"judge:{report.report_id}".encode()).hexdigest()[:16]
    spans = _paper(spans)
    messages = _prompt(record, report, spans, venue, form)
    merit = _merit(record)
    request = LLMRequest(
        model=binding.route, messages=messages, inference=binding.inference, seed=0,
        response_format=JsonSchemaFormat(name="judge_output", json_schema=_schema(merit)),
        tags={"run_id": run_id, "turn_id": turn_id, "participant_id": JUDGE_ID,
              "kind": TurnKind.ADJUDICATE.value, "phase": JUDGE_PHASE},
    )  # fmt: skip
    text = review_text(report, record.spec.criteria)
    base: dict[str, Any] = {
        "report_id": report.report_id, "template_id": report.template_id,
        "revision": report.revision, "model": binding.route, "self_judged": self_judged,
        "same_family": same_family, "text_sha": hashlib.sha256(text.encode()).hexdigest(),
    }  # fmt: skip
    attempts: list[dict[str, Any]] = []
    result: LLMResult | None = None
    judgment: Judgment | None = None
    started = time.monotonic()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            result = await ctx.llm.generate(request)
            out = _parse(result.content)
            judgment = Judgment(
                **base, status="completed", created_at=now_iso(),
                scores={k: int(out.get("scores", {}).get(k, 0)) for k in SCORES},
                verdict=_verdict(out.get("verdict")) if merit is not None else None,
                findings=_findings(out["findings"], text, spans),
            )  # fmt: skip
            attempts.append({"attempt": attempt, "content": result.content})
            break
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            attempts.append({"attempt": attempt, "error": error,
                             "content": result.content if result else None})  # fmt: skip
            log.warning("judging report %s failed: %s", report.report_id, error)
    if judgment is None:
        judgment = Judgment(
            **base, status="failed", created_at=now_iso(), error=attempts[-1]["error"]
        )
    await _record(ctx, run_id, turn_id, request, attempts, result, judgment, started)
    return judgment


async def _record(
    ctx: KernelContext, run_id: str, turn_id: str, request: LLMRequest,
    attempts: list[dict[str, Any]], result: LLMResult | None, judgment: Judgment,
    started: float,
) -> None:  # fmt: skip
    messages = [m.model_dump(mode="json") for m in request.messages]
    prompt_bytes = json.dumps(messages, sort_keys=True).encode("utf-8")
    async with ctx.store.tx() as tx:
        prompt = await ctx.store.artifacts.put(tx, prompt_bytes, "application/json")
        transcript = await ctx.store.artifacts.put(
            tx, json.dumps(attempts).encode("utf-8"), "application/json"
        )
        await ctx.store.turns.upsert(tx, TurnRow(
            run_id=run_id, turn_id=turn_id, participant_id=JUDGE_ID,
            kind=TurnKind.ADJUDICATE.value, phase=JUDGE_PHASE, round=0,
            status="accepted" if judgment.status == "completed" else "failed",
            attempts=len(attempts), request_hash=hashlib.sha256(prompt_bytes).hexdigest(),
            prompt_artifact=prompt, transcript_artifact=transcript,
            output=judgment.model_dump(mode="json"), model_requested=request.model,
            model_served=result.model_served if result else None,
            usage=result.usage.model_dump(mode="json") if result else {},
            latency_ms=int((time.monotonic() - started) * 1000), error=judgment.error,
            created_at=judgment.created_at, finished_at=now_iso(),
        ))  # fmt: skip
        grounded = [f for f in judgment.findings if f.grounded]
        event = await ctx.store.events.append(tx, run_id, JUDGED, {
            "report_id": judgment.report_id, "revision": judgment.revision,
            "status": judgment.status, "findings": len(judgment.findings),
            "grounded_findings": len(grounded),
        })  # fmt: skip
    ctx.events.publish([event])


async def judgments(ctx: KernelContext, run_id: str) -> dict[str, Judgment]:
    """The latest judgment of each report of the run, by template id."""
    latest: dict[str, Judgment] = {}
    for row in await ctx.store.turns.list_for_run(run_id):
        if row.phase != JUDGE_PHASE or not isinstance(row.output, dict):
            continue
        j = Judgment.model_validate(row.output)
        prev = latest.get(j.template_id)
        if prev is None or (j.revision, j.created_at) >= (prev.revision, prev.created_at):
            latest[j.template_id] = j
    return latest
