"""Import a program from a call for papers and a Linklings review form (S3.02).

The CFP gives the ``VenueProfile`` by rule (``cfp.py``). The form's structure
(titles, options, instructions, required flags) is parsed by rule as well
(``linklings.py``), so criterion labels and field options are the form's own
text. One LLM call on the lineup's ``fast_structured`` role decides what rule
cannot: whether each choice question judges the paper (a criterion the panel
decides) or describes the reviewer (a human field), the scale value of each
option, and a description of each criterion with quotes from the form. The
form's question template is ingested as a source, and every quote is checked
against its span; a criterion without a verified quote fails the import.

The result is stored as a ``draft`` program. Launch refuses it until a human
confirms it (``ProgramStore.confirm``).
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

from apps.review.policy.policy import load_prompt
from apps.review.programs.cfp import extract_venue
from apps.review.programs.linklings import FormQuestion, LinklingsTemplate, parse_linklings, slug
from apps.review.programs.models import FormField, ImportOrigin, Program, ReviewForm, VenueProfile
from apps.review.programs.store import ProgramStore
from protoneo.sdk import (
    ChatMessage,
    Citation,
    Criterion,
    DecisionRule,
    JsonSchemaFormat,
    KernelContext,
    LLMRequest,
    LLMResult,
    Scale,
    ScaleValue,
    Span,
    ValidationFailed,
    served_model_matches,
    verify_quote,
)

__all__ = ["IMPORT_ROLE", "ImportResult", "import_program"]

IMPORT_ROLE = "fast_structured"
MAX_ATTEMPTS = 3

_SYSTEM_PROMPT = "form_mapping.md"


@dataclass(frozen=True)
class ImportResult:
    program: Program
    model: str
    attempts: int
    seconds: float


@dataclass(frozen=True)
class _Mapping:
    answered_by: str
    scale: str
    values: list[ScaleValue]
    description: str
    citations: list[Citation]


async def import_program(
    ctx: KernelContext,
    *,
    program_id: str,
    form_text: str,
    cfp_text: str | None = None,
    cfp_ref: str | None = None,
    base: str = "adaptive_venue",
    name: str | None = None,
    seed: int = 0,
) -> ImportResult:
    """Build and store a draft program from a Linklings form and an optional CFP."""
    started = time.monotonic()
    template = parse_linklings(form_text)
    venue = extract_venue(cfp_text, name=name) if cfp_text else None
    title = name or (venue.name if venue else program_id)
    source = await ctx.sources.ingest_text(
        template.text, title=f"{title} review form", mime="text/plain"
    )
    if source.status != "ready":
        raise ValidationFailed(f"ingesting the review form failed: {source.error}")
    spans = await ctx.sources.spans(source.source_id)
    mappings, model, attempts = await _classify(ctx, template, spans, seed)
    criteria, form, evidence = _assemble(template, mappings)
    origin = ImportOrigin(
        form_source_id=source.source_id, cfp=cfp_ref, model=model, evidence=evidence
    )
    data = await _program_data(ctx, base, program_id, title, criteria, form, venue, origin)
    program = await ProgramStore(ctx).create(data)
    return ImportResult(program, model, attempts, time.monotonic() - started)


async def _program_data(
    ctx: KernelContext,
    base: str,
    program_id: str,
    title: str,
    criteria: list[Criterion],
    form: ReviewForm,
    venue: VenueProfile | None,
    origin: ImportOrigin,
) -> dict[str, Any]:
    """The base program's panel and protocol with the imported criteria, form and venue."""
    data = (await ProgramStore(ctx).get(base)).model_dump(mode="json")
    data.update(
        program_id=program_id, name=title, kind="venue", status="draft",
        criteria=[c.model_dump(mode="json") for c in criteria],
        review_form=form.model_dump(mode="json"),
        venue=venue.model_dump(mode="json") if venue else None,
        origin=origin.model_dump(mode="json"),
    )  # fmt: skip
    return data


# The LLM call


async def _classify(
    ctx: KernelContext, template: LinklingsTemplate, spans: list[Span], seed: int
) -> tuple[dict[str, _Mapping], str, int]:
    if ctx.lineup is None:
        raise ValidationFailed("program import needs a lineup: set PROTONEO_LINEUP or --lineup")
    binding = ctx.lineup.resolve(IMPORT_ROLE)
    choices = [q for q in template.questions if q.kind == "choice"]
    if not choices:
        return {}, binding.route, 0
    schema = _schema([slug(q.title) for q in choices])
    fmt = None
    if ctx.llm.capabilities(binding.route).json_schema:
        fmt = JsonSchemaFormat(name="form_mapping", json_schema=schema)
    messages = [
        ChatMessage(role="system", content=load_prompt(_SYSTEM_PROMPT)),
        ChatMessage(role="user", content=_prompt(choices, spans)),
    ]
    problems: list[str] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        req = LLMRequest(
            model=binding.route, messages=messages, response_format=fmt,
            inference=binding.inference, seed=seed + attempt - 1,
            tags={"app": "review", "kind": "program_import", "attempt": str(attempt)},
        )  # fmt: skip
        result = await ctx.llm.generate(req)
        _check_served(req, result)
        mappings, problems = _interpret(result.content, choices, spans)
        if not problems:
            return mappings, binding.route, attempt
        messages = [
            *messages,
            ChatMessage(role="assistant", content=result.content),
            ChatMessage(role="user", content=_retry(problems)),
        ]
    raise ValidationFailed(
        f"the review form mapping failed after {MAX_ATTEMPTS} attempts", errors=problems
    )


def _check_served(req: LLMRequest, result: LLMResult) -> None:
    if not served_model_matches(req.model, result.model_served):
        raise ValidationFailed(
            f"served model {result.model_served!r} instead of the requested {req.model!r}"
        )


def _prompt(choices: list[FormQuestion], spans: list[Span]) -> str:
    form = "\n\n".join(f"⟦s:{s.seq}⟧ {s.text}" for s in spans)
    listed = []
    for q in choices:
        options = "\n".join(f"  - {o}" for o in q.options)
        listed.append(f"field_id: {slug(q.title)}\nquestion: {q.title}\noptions:\n{options}")
    return (
        "Form text:\n\n"
        + form
        + "\n\nChoice questions to map, each exactly once:\n\n"
        + "\n\n".join(listed)
    )


def _retry(problems: list[str]) -> str:
    lines = "\n".join(f"- {p}" for p in problems)
    return f"The mapping has problems:\n{lines}\nReturn the whole corrected JSON object."


def _schema(field_ids: list[str]) -> dict[str, Any]:
    citation = {
        "type": "object", "additionalProperties": False, "required": ["span", "quote"],
        "properties": {"span": {"type": "string"}, "quote": {"type": "string"}},
    }  # fmt: skip
    item = {
        "type": "object",
        "additionalProperties": False,
        "required": ["field_id", "answered_by", "scale", "values", "description", "citations"],
        "properties": {
            "field_id": {"type": "string", "enum": field_ids},
            "answered_by": {"type": "string", "enum": ["panel", "human"]},
            "scale": {"type": "string", "enum": ["ordinal", "boolean", "categorical"]},
            "values": {"type": "array", "items": {"type": ["integer", "boolean", "string"]}},
            "description": {"type": "string"},
            "citations": {"type": "array", "items": citation},
        },
    }
    return {
        "type": "object", "additionalProperties": False, "required": ["questions"],
        "properties": {"questions": {"type": "array", "items": item}},
    }  # fmt: skip


# Interpretation


def _interpret(
    content: str, choices: list[FormQuestion], spans: list[Span]
) -> tuple[dict[str, _Mapping], list[str]]:
    try:
        output = json.loads(_json_object(content))
        items = output["questions"]
        assert isinstance(items, list)
    except (ValueError, KeyError, TypeError, AssertionError):
        return {}, ["the output is not a JSON object with a 'questions' array"]
    by_id = {slug(q.title): q for q in choices}
    mappings: dict[str, _Mapping] = {}
    problems: list[str] = []
    for item in items:
        fid = item.get("field_id") if isinstance(item, dict) else None
        if fid not in by_id:
            problems.append(f"unknown field_id {fid!r}; use one of {sorted(by_id)}")
        elif fid in mappings:
            problems.append(f"{fid}: mapped more than once")
        else:
            mapping, issues = _mapping(by_id[fid], item, spans)
            problems += [f"{fid}: {i}" for i in issues]
            if mapping is not None:
                mappings[fid] = mapping
    missing = sorted(set(by_id) - set(mappings) - {p.split(":")[0] for p in problems})
    problems += [f"{fid}: missing from the output" for fid in missing]
    return mappings, problems


def _json_object(content: str) -> str:
    start, end = content.find("{"), content.rfind("}")
    return content[start : end + 1] if 0 <= start < end else content


def _mapping(
    q: FormQuestion, item: dict[str, Any], spans: list[Span]
) -> tuple[_Mapping | None, list[str]]:
    answered_by = str(item.get("answered_by", ""))
    scale = str(item.get("scale", ""))
    citations = _verified(item.get("citations"), spans)
    if answered_by == "human":
        return _Mapping("human", scale, [], "", citations), []
    issues = _value_issues(q, scale, item.get("values"))
    description = str(item.get("description", "")).strip()
    if not description:
        issues.append("the description is empty")
    if not citations:
        issues.append("no citation quote was found verbatim in the span it names")
    if issues:
        return None, issues
    values = list(q.options) if scale == "categorical" else list(item["values"])
    return _Mapping("panel", scale, values, description, citations), []


def _value_issues(q: FormQuestion, scale: str, values: Any) -> list[str]:
    if not isinstance(values, list) or len(values) != len(q.options):
        return [f"give exactly {len(q.options)} values, one per option in order"]
    if scale == "boolean":
        ok = all(isinstance(v, bool) for v in values) and set(values) == {False, True}
        return [] if ok else ["a boolean scale needs the values false and true"]
    if scale == "ordinal":
        ints = [v for v in values if isinstance(v, int) and not isinstance(v, bool)]
        lo = min(ints, default=0)
        if len(ints) != len(values) or sorted(ints) != list(range(lo, lo + len(ints))):
            return ["ordinal values must be distinct consecutive integers, one per option"]
        return []
    return [] if scale == "categorical" else [f"unknown scale {scale!r}"]


def _verified(raw: Any, spans: list[Span]) -> list[Citation]:
    by_seq = {s.seq: s for s in spans}
    out: list[Citation] = []
    for c in raw if isinstance(raw, list) else []:
        if not isinstance(c, dict):
            continue
        ref = str(c.get("span", "")).strip("⟦⟧[] ")
        seq = ref.rsplit(":", 1)[-1]
        span = by_seq.get(int(seq)) if seq.isdigit() else None
        quote = str(c.get("quote", ""))[:600]
        if span is not None and verify_quote(quote, span, _neighbors(span, by_seq)) == "verified":
            out.append(Citation(span_id=span.span_id, quote=quote, status="verified"))
    return out


def _neighbors(span: Span, by_seq: dict[int, Span]) -> tuple[Span | None, Span | None]:
    return by_seq.get(span.seq - 1), by_seq.get(span.seq + 1)


# Assembly


def _assemble(
    template: LinklingsTemplate, mappings: dict[str, _Mapping]
) -> tuple[list[Criterion], ReviewForm, dict[str, list[Citation]]]:
    criteria: list[Criterion] = []
    fields: list[FormField] = []
    evidence: dict[str, list[Citation]] = {}
    for q in template.questions:
        fid = slug(q.title)
        m = mappings.get(fid)
        if q.kind == "text":
            fields.append(_field(q, source="section", ref=fid))
        elif q.kind == "choice" and m is not None and m.answered_by == "panel":
            criteria.append(_criterion(q, m))
            fields.append(_field(q, source="criterion", ref=fid, values=m.values))
            evidence[fid] = m.citations
        else:
            fields.append(_field(q, source="human"))
    if not criteria:
        raise ValidationFailed("the review form has no question the panel can decide")
    return criteria, ReviewForm(format="linklings", fields=fields), evidence


def _field(
    q: FormQuestion, *, source: str, ref: str | None = None, values: list[ScaleValue] | None = None
) -> FormField:
    return FormField.model_validate({
        "field_id": slug(q.title), "question": q.question, "instructions": q.instructions,
        "kind": q.kind, "required": q.required, "options": q.options, "source": source,
        "ref": ref, "values": values or [],
    })  # fmt: skip


def _criterion(q: FormQuestion, m: _Mapping) -> Criterion:
    if m.scale == "ordinal":
        ranked = sorted(zip(m.values, q.options, strict=True), key=lambda p: int(p[0]))
        scale = Scale(
            kind="ordinal", min=int(ranked[0][0]), max=int(ranked[-1][0]), step=1,
            labels=[label for _, label in ranked],
        )  # fmt: skip
        rule: DecisionRule = "median"
    else:
        scale = (
            Scale(kind="boolean")
            if m.scale == "boolean"
            else Scale(kind="categorical", options=list(q.options))
        )
        rule = "majority"
    return Criterion(
        criterion_id=slug(q.title), title=q.title, description=m.description,
        scale=scale, decision_rule=rule,
    )  # fmt: skip
