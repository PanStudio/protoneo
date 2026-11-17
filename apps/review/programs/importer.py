"""Import a program from a call for papers and a Linklings review form (S3.02).

The CFP gives the ``VenueProfile`` by rule (``cfp.py``). The form's structure
(titles, options, instructions, required flags) is parsed by rule as well
(``linklings.py``), so criterion labels and field options are the form's own
text. One LLM call on the lineup's ``fast_structured`` role decides what rule
cannot: whether each question judges the paper (a criterion the panel decides,
or a section the panel drafts) or describes the reviewer (a human field), the
scale value of each option, and a description of each criterion with quotes
from the form. Numbered options keep their numbers, but which end is better
comes from the mapping: a form may list its best option first. The
form's question template is ingested as a source, and every quote is checked
against its span; a criterion without a verified quote fails the import.

The result is stored as a ``draft`` program. Launch refuses it until a human
confirms it (``ProgramStore.confirm``).
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any

from apps.review.linklings import FormQuestion, LinklingsTemplate, parse_linklings, slug
from apps.review.policy.policy import load_prompt
from apps.review.programs.cfp import extract_venue
from apps.review.programs.models import (
    FormField,
    ImportOrigin,
    Program,
    ReviewForm,
    VenueProfile,
    yes_no_labels,
)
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
_LEADING_INT = re.compile(r"^\s*(\d+)\s*[.):]")
_BETTER = ("higher_numbers", "lower_numbers")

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
    """The base program's panel and protocol with the imported criteria, form and venue.
    An imported form adds the reviewer report, whose sections the form exporter fills."""
    data = (await ProgramStore(ctx).get(base)).model_dump(mode="json")
    reports = [*data.get("reports", [])]
    if "reviewer_report" not in reports:
        reports.append("reviewer_report")
    data.update(
        program_id=program_id, name=title, kind="venue", status="draft", reports=reports,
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
    choices = [q for q in template.questions if q.kind in ("choice", "text")]
    if not any(q.kind == "choice" for q in choices):
        return {}, binding.route, 0
    schema = _schema(choices)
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
        if q.kind == "text":
            listed.append(f"{slug(q.title)}: {q.title}\n(a text question: give answered_by only)")
            continue
        options = "\n".join(f"  - {o}" for o in q.options)
        listed.append(f"{slug(q.title)}: {q.title}\noptions:\n{options}{_asks(q)}")
    return (
        "Form text:\n\n" + form + "\n\nQuestions to map, one entry per key:\n\n"
        + "\n\n".join(listed)
    )  # fmt: skip


def _asks(q: FormQuestion) -> str:
    fixed = rule_scale(q)
    if fixed is None:
        return "\n(give scale and ranks for this question)"
    return "\n(give better for this question)" if fixed[0] == "ordinal" else ""


def _retry(problems: list[str]) -> str:
    lines = "\n".join(f"- {p}" for p in problems)
    return f"The mapping has problems:\n{lines}\nReturn the whole corrected JSON object."


def _schema(choices: list[FormQuestion]) -> dict[str, Any]:
    """One required entry per choice question, so each is mapped exactly once."""
    citation = {
        "type": "object", "additionalProperties": False, "required": ["span", "quote"],
        "properties": {"span": {"type": "string"}, "quote": {"type": "string"}},
    }  # fmt: skip
    entries: dict[str, Any] = {}
    for q in choices:
        props: dict[str, Any] = {"answered_by": {"type": "string", "enum": ["panel", "human"]}}
        if q.kind == "choice":
            props["description"] = {"type": "string"}
            props["citations"] = {"type": "array", "items": citation}
        fixed = rule_scale(q) if q.kind == "choice" else ("text", [])
        if fixed is None:
            props["scale"] = {"type": "string", "enum": ["ordinal", "categorical"]}
            props["ranks"] = {"type": "array", "items": {"type": "integer"}}
        elif fixed[0] == "ordinal":
            props["better"] = {"type": "string", "enum": list(_BETTER)}
        entries[slug(q.title)] = {
            "type": "object", "additionalProperties": False,
            "required": list(props), "properties": props,
        }  # fmt: skip
    return {
        "type": "object", "additionalProperties": False,
        "required": list(entries), "properties": entries,
    }  # fmt: skip


def rule_scale(q: FormQuestion) -> tuple[str, list[ScaleValue]] | None:
    """The scale and option values the option texts state: leading integers, or no/yes.
    Leading integers are the numbers as written; ``_numbered`` orients them."""
    numbers = [_LEADING_INT.match(o) for o in q.options]
    if all(numbers):
        ints = [int(m.group(1)) for m in numbers if m]
        if sorted(ints) == list(range(min(ints), min(ints) + len(ints))):
            return "ordinal", list(ints)
    words = [o.strip().split(" ", 1)[0].strip("().:,").lower() for o in q.options]
    if sorted(words) == ["no", "yes"]:
        return "boolean", [w == "yes" for w in words]
    return None


# Interpretation


def _interpret(
    content: str, choices: list[FormQuestion], spans: list[Span]
) -> tuple[dict[str, _Mapping], list[str]]:
    try:
        output = json.loads(_json_object(content))
        assert isinstance(output, dict)
    except (ValueError, AssertionError):
        return {}, ["the output is not a JSON object keyed by question"]
    mappings: dict[str, _Mapping] = {}
    problems: list[str] = []
    for q in choices:
        fid = slug(q.title)
        item = output.get(fid)
        if not isinstance(item, dict):
            problems.append(f"{fid}: missing from the output")
            continue
        mapping, issues = _mapping(q, item, spans)
        problems += [f"{fid}: {i}" for i in issues]
        if mapping is not None:
            mappings[fid] = mapping
    return mappings, problems


def _json_object(content: str) -> str:
    start, end = content.find("{"), content.rfind("}")
    return content[start : end + 1] if 0 <= start < end else content


def _mapping(
    q: FormQuestion, item: dict[str, Any], spans: list[Span]
) -> tuple[_Mapping | None, list[str]]:
    citations = _verified(item.get("citations"), spans)
    if item.get("answered_by") == "human":
        return _Mapping("human", "", [], "", citations), []
    if item.get("answered_by") != "panel":
        return None, ["answered_by must be panel or human"]
    if q.kind == "text":
        return _Mapping("panel", "", [], "", citations), []
    issues: list[str] = []
    fixed = rule_scale(q)
    if fixed is not None and fixed[0] == "ordinal":
        scale, values = "ordinal", _numbered(fixed[1], item, issues)
    else:
        scale, values = fixed if fixed else _ranked(q, item, issues)
    description = str(item.get("description", "")).strip()
    if not description:
        issues.append("the description is empty")
    if not citations:
        issues.append("no citation quote was found verbatim in the span it names")
    if issues:
        return None, issues
    return _Mapping("panel", scale, values, description, citations), []


def _numbered(
    numbers: list[ScaleValue], item: dict[str, Any], issues: list[str]
) -> list[ScaleValue]:
    """Scale values for numbered options, oriented so a higher value is better. A form
    numbering its best option 1 gets its numbers mirrored: ``1. Strong accept`` of 1..5
    takes the value 5, and the exported option is still the form's own text."""
    better = item.get("better")
    if better not in _BETTER:
        issues.append(f"better must be one of {list(_BETTER)}")
        return numbers
    if better == "higher_numbers":
        return numbers
    ints = [int(n) for n in numbers]
    return [min(ints) + max(ints) - n for n in ints]


def _ranked(
    q: FormQuestion, item: dict[str, Any], issues: list[str]
) -> tuple[str, list[ScaleValue]]:
    """Scale and values the model gave for options that state no value themselves."""
    if item.get("scale") == "categorical":
        return "categorical", list(q.options)
    ranks = item.get("ranks")
    ints = [r for r in ranks if isinstance(r, int) and not isinstance(r, bool)] if isinstance(
        ranks, list
    ) else []  # fmt: skip
    if len(ints) != len(q.options) or sorted(ints) != list(range(1, len(ints) + 1)):
        issues.append(f"ranks must be 1..{len(q.options)}, one per option in order")
    return "ordinal", list(ints)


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
        if q.kind == "text" and m is not None and m.answered_by == "human":
            fields.append(_field(q, source="human"))
        elif q.kind == "text":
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
    elif m.scale == "boolean":
        scale = Scale(kind="boolean", labels=yes_no_labels(q.options, m.values))
        rule = "majority"
    else:
        scale = Scale(kind="categorical", options=list(q.options))
        rule = "majority"
    return Criterion(
        criterion_id=slug(q.title), title=q.title, description=m.description,
        scale=scale, decision_rule=rule,
    )  # fmt: skip
