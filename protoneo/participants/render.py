"""The default turn prompt, the retry prompt and the context budget check (§8.2, §8.4).

The system message holds the policy's rules, and the user message opens with
the SOURCE section and the criteria. Those parts are identical for every
participant and every turn of a run, so servers with a prefix cache reuse them
across seats. The persona comes next, then the parts that change per turn
(task, ledger, agenda, open items, output schema).

Rendered text never contains participant IDs or model names: the ledger view
labels speakers (``You``, ``Panelist A``).
"""

from __future__ import annotations

from collections.abc import Sequence

from protoneo.core.canonical import canonical_json
from protoneo.core.errors import ContextBudgetExceeded
from protoneo.core.scale import Scale
from protoneo.core.spec import Criterion, ParticipantSpec, RunSpec, Span
from protoneo.core.turns import AgendaItem, TurnRequest
from protoneo.ledger.views import LedgerView
from protoneo.participants.source_mode import SOURCE_SHARE, source_note
from protoneo.policy.base import OutputContract, Policy, RenderedPrompt
from protoneo.sources.render import estimate_tokens, render_full

__all__ = [
    "SOURCE_SHARE",
    "check_context_budget",
    "default_render",
    "describe_scale",
    "render_retry",
    "render_source",
    "render_system",
    "render_user",
]

_ONLY_JSON = "Return only one JSON object matching the schema, with no text before or after it."


def _section(title: str, body: str) -> str:
    return f"=== {title} ===\n{body.strip()}"


def render_system(participant: ParticipantSpec, policy: Policy, spec: RunSpec) -> str:
    """The policy's system rules. The persona follows the source in the user message."""
    return policy.system_rules(participant, spec).strip()


def render_source(spans: Sequence[Span]) -> str:
    """The SOURCE section body: the marker note and every span with its marker."""
    if not spans:
        return "(no source)"
    return f"{source_note(spans)}\n\n{render_full(spans)}"


def describe_scale(scale: Scale) -> str:
    """The allowed values of a scale in prompt form, with ordinal labels."""
    if scale.kind == "boolean":
        return "true or false"
    if scale.kind == "text":
        return "free text"
    if scale.kind == "categorical":
        return "one of: " + ", ".join(f'"{o}"' for o in scale.options)
    if scale.is_label_ordinal:
        return "one of, from lowest to highest: " + ", ".join(f'"{x}"' for x in scale.labels)
    levels = scale.levels()
    if scale.kind == "ordinal" and levels is not None:
        shown = [f"{v} = {scale.label_for(v)}" if scale.labels else str(v) for v in levels]
        return "one of, from lowest to highest: " + "; ".join(shown)
    step = f" in steps of {scale.step:g}" if scale.step is not None else ""
    return f"a number from {scale.min:g} to {scale.max:g}{step}"


def _criterion(c: Criterion) -> str:
    head = f"- {c.criterion_id}: {c.title}"
    if c.description:
        head += f". {c.description.strip()}"
    return f"{head}\n  Values: {describe_scale(c.scale)}"


def _agenda_line(item: AgendaItem, view: LedgerView, criteria: dict[str, Criterion]) -> str:
    note = f" ({item.note})" if item.note else ""
    if item.kind == "criterion":
        crit = criteria.get(item.ref)
        title = f": {crit.title}" if crit is not None else ""
        return f"- criterion {item.ref}{title}{note}"
    if item.kind == "event":
        if not view.is_visible(item.ref):
            return f"- event {item.ref} (not visible to you){note}"
        return f"- {view.render_event(view.event(item.ref), criteria)}{note}"
    return f"- {item.ref}{note}"


def _task(req: TurnRequest, contract: OutputContract) -> str:
    lines = [f"Turn: {req.kind.value}, phase {req.phase}, round {req.round}."]
    if req.instructions.strip():
        lines.append(req.instructions.strip())
    lines.append(contract.instructions.strip())
    return "\n\n".join(lines)


def _ledger(view: LedgerView, criteria: Sequence[Criterion]) -> str:
    if not view.events:
        return "(empty)"
    notes = {
        "blind": "You see only your own earlier events.",
        "anonymized": "Other participants appear as Panelist labels.",
        "open": "Other participants appear as Panelist labels with their roles.",
    }
    return f"{notes[view.visibility]}\n{view.render(criteria)}"


def _output(contract: OutputContract) -> str:
    lines = ["JSON Schema:", canonical_json(contract.schema_)]
    for example in contract.examples:
        lines += ["Example:", canonical_json(example)]
    lines.append(_ONLY_JSON)
    return "\n".join(lines)


def render_user(
    req: TurnRequest,
    view: LedgerView,
    spec: RunSpec,
    contract: OutputContract,
    source: str,
) -> str:
    """The user message. ``source`` is the SOURCE section body from ``render_source``."""
    criteria = {c.criterion_id: c for c in spec.criteria}
    sections = [_section("SOURCE", source)]
    if spec.criteria:
        sections.append(_section("CRITERIA", "\n".join(_criterion(c) for c in spec.criteria)))
    persona = spec.participant(req.participant_id).persona.strip()
    if persona:
        sections.append(_section("YOUR ROLE", persona))
    sections += [
        _section("TASK", _task(req, contract)),
        _section("LEDGER", _ledger(view, spec.criteria)),
    ]
    if req.agenda:
        agenda = "\n".join(_agenda_line(a, view, criteria) for a in req.agenda)
        sections.append(_section("AGENDA", agenda))
    sections += [
        _section("ITEMS ADDRESSED TO YOU", view.render_open_items(spec.criteria)),
        _section("OUTPUT", _output(contract)),
    ]
    return "\n\n".join(sections)


def default_render(
    req: TurnRequest,
    view: LedgerView,
    spec: RunSpec,
    participant: ParticipantSpec,
    policy: Policy,
    contract: OutputContract,
    spans: Sequence[Span],
) -> RenderedPrompt:
    """The kernel's prompt for a turn when the policy does not render one."""
    user = render_user(req, view, spec, contract, render_source(spans))
    return RenderedPrompt(system=render_system(participant, policy, spec), user=user)


def render_retry(
    user: str,
    violations: Sequence[str],
    contract: OutputContract,
    earlier: Sequence[str] = (),
) -> str:
    """The original user message plus the violations and the restated contract.

    The rejected output is never included, so the model cannot copy it forward
    as if it were evidence (§8.2). ``earlier`` holds what attempts before the last
    were rejected for: each retry starts fresh, and without them a model fixes the
    one problem it is shown and breaks the one it fixed the time before.
    """
    listed = "\n".join(f"- {v}" for v in violations)
    kept = [v for v in dict.fromkeys(earlier) if v not in violations]
    if kept:
        before = "\n".join(f"- {v}" for v in kept)
        listed += f"\n\nEarlier attempts were also rejected for these. Keep them fixed:\n{before}"
    body = (
        f"Your previous answer was not accepted. Fix every problem below.\n{listed}\n\n"
        f"The output contract again:\n{contract.instructions.strip()}\n\n{_ONLY_JSON}"
    )
    return f"{user}\n\n{_section('PREVIOUS ATTEMPT WAS REJECTED', body)}"


def check_context_budget(
    prompt: RenderedPrompt,
    source: str | None,
    *,
    context_window: int,
    max_tokens: int,
    model_info: object | None = None,
) -> None:
    """Raise ``ContextBudgetExceeded`` when the prompt or the source does not fit (rule 10).

    ``source`` is the rendered source text when the kernel rendered the prompt,
    or ``None`` for a policy-rendered prompt, where only the total is checked.
    A ``context_window`` of 0 means the window is unknown and nothing is checked.
    """
    if context_window <= 0:
        return
    if source is not None:
        source_tokens = estimate_tokens(source, model_info)
        limit = int(SOURCE_SHARE * context_window)
        if source_tokens > limit:
            raise ContextBudgetExceeded(
                f"the source needs about {source_tokens} tokens, over the full-mode limit of "
                f"{limit} ({SOURCE_SHARE:.0%} of a {context_window}-token context window)"
            )
    prompt_tokens = estimate_tokens(prompt.system + "\n" + prompt.user, model_info)
    if prompt_tokens + max_tokens > context_window:
        raise ContextBudgetExceeded(
            f"the prompt needs about {prompt_tokens} tokens plus {max_tokens} for the answer, "
            f"over the {context_window}-token context window"
        )
