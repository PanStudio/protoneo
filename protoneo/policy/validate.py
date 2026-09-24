"""Kernel validation of event drafts (architecture §8.6).

``validate_drafts`` applies the rules no policy can bypass: allowed kinds per
turn kind, reference resolution, criteria and scales, the own-event rules and
the stance basis rule (I-9, D-07). It returns one plain message per problem,
naming the draft's ``local_id`` and what to fix, so the executor can send the
list back to the model in a retry prompt. An empty list means the drafts pass.

Validation does not rewrite drafts. Once it passes, the executor calls
``resolve_drafts`` to map ``addressed_to`` labels to participant IDs. Targets
stay as event IDs or same-turn local IDs; the commit step maps local IDs.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from types import MappingProxyType

from protoneo.core.errors import ContractViolation
from protoneo.core.spec import Criterion, RunSpec
from protoneo.core.turns import TurnKind, TurnRequest
from protoneo.ledger.types import EventKind, LedgerEventDraft
from protoneo.ledger.views import LedgerView

__all__ = ["ALLOWED_KINDS", "BASIS_KINDS", "RULING_OUTCOMES", "resolve_drafts", "validate_drafts"]

_ALL: frozenset[EventKind] = frozenset(
    {
        "claim", "evidence", "support", "challenge", "question", "answer", "concession",
        "retract", "correction", "stance", "ruling", "decision", "note",
    }
)  # fmt: skip

ALLOWED_KINDS: Mapping[TurnKind, frozenset[EventKind]] = MappingProxyType(
    {
        TurnKind.ASSESS: frozenset({"claim", "evidence", "question", "stance", "note"}),
        TurnKind.RESPOND: _ALL - {"ruling", "decision"},
        TurnKind.CROSS_EXAMINE: frozenset({"challenge", "question", "claim", "note"}),
        TurnKind.SYNTHESIZE: frozenset({"note", "support", "decision"}),
        TurnKind.ADJUDICATE: frozenset({"ruling", "decision", "note"}),
        TurnKind.VOTE: frozenset({"stance"}),
        TurnKind.INTERVIEW: frozenset({"answer", "note"}),
        TurnKind.WRITE: frozenset({"note"}),
        TurnKind.CLERK: frozenset({"claim", "evidence", "stance", "question", "challenge", "note"}),
        TurnKind.MODERATE: frozenset({"note"}),
    }
)
"""Event kinds each turn kind may emit. A ``synthesize`` decision also needs a chair criterion."""

BASIS_KINDS: frozenset[str] = frozenset({"claim", "evidence", "challenge", "correction", "ruling"})
"""Event kinds that can justify a stance change. Stances never can (I-9)."""

RULING_OUTCOMES: frozenset[str] = frozenset({"upheld", "overturned", "unresolved"})


def validate_drafts(
    drafts: Sequence[LedgerEventDraft],
    req: TurnRequest,
    view: LedgerView,
    spec: RunSpec,
    *,
    speaker: str,
) -> list[str]:
    """Every §8.6 violation in ``drafts`` spoken by ``speaker``, as retry-ready messages."""
    criteria = {c.criterion_id: c for c in spec.criteria}
    local_ids = {d.local_id for d in drafts}
    messages = _check_local_ids(drafts, view)
    earlier: set[str] = set()
    for d in drafts:
        problems = [
            *_check_kind(d, req, spec, criteria, speaker),
            *_check_targets(d, earlier, local_ids, view),
            *_check_addressees(d, view),
            *_check_citations(d, view),
            *_check_criterion(d, criteria),
            *_check_own_events(d, view, speaker),
        ]
        if req.require_basis_for_change:
            problems += _check_basis(d, view, speaker)
        messages += [f"{d.local_id} ({d.kind}): {p}" for p in problems]
        earlier.add(d.local_id)
    return messages


def resolve_drafts(drafts: Sequence[LedgerEventDraft], view: LedgerView) -> list[LedgerEventDraft]:
    """Drafts with ``addressed_to`` labels mapped to participant IDs. IDs pass through."""
    out: list[LedgerEventDraft] = []
    for d in drafts:
        resolved = [view.resolve_participant(a) for a in d.addressed_to]
        missing = [a for a, pid in zip(d.addressed_to, resolved, strict=True) if pid is None]
        if missing:
            raise ContractViolation(
                [
                    f"{d.local_id} ({d.kind}): addressed_to {m!r} is not a participant"
                    for m in missing
                ]
            )
        out.append(d.model_copy(update={"addressed_to": [p for p in resolved if p is not None]}))
    return out


# Rules


def _check_local_ids(drafts: Sequence[LedgerEventDraft], view: LedgerView) -> list[str]:
    counts = Counter(d.local_id for d in drafts)
    messages = [
        f"{lid}: local_id is used by {n} events in this turn; give each event its own local_id"
        for lid, n in counts.items()
        if n > 1
    ]
    messages += [
        f"{lid}: local_id collides with ledger event ID {lid!r}; pick a local_id such as 'c1'"
        for lid in counts
        if lid in view.state
    ]
    return messages


def _check_kind(
    d: LedgerEventDraft,
    req: TurnRequest,
    spec: RunSpec,
    criteria: Mapping[str, Criterion],
    speaker: str,
) -> list[str]:
    allowed = ALLOWED_KINDS[req.kind]
    if d.kind not in allowed:
        return [
            f"kind {d.kind!r} is not allowed in a {req.kind.value} turn; "
            f"use one of {sorted(allowed)}"
        ]
    problems: list[str] = []
    if d.kind == "decision" and req.kind is TurnKind.SYNTHESIZE:
        crit = criteria.get(d.criterion_id or "")
        if crit is not None and crit.decision_rule != "chair":
            problems.append(
                f"a synthesize turn may decide only criteria with decision_rule 'chair'; "
                f"{crit.criterion_id!r} uses {crit.decision_rule!r}, so drop this decision"
            )
    if d.kind == "ruling":
        if not _has_capability(spec, speaker, "adjudicate"):
            problems.append("only a participant with the adjudicate capability may rule")
        if d.ext.get("outcome") not in RULING_OUTCOMES:
            problems.append(f"ext.outcome must be one of {sorted(RULING_OUTCOMES)}")
    return problems


def _check_targets(
    d: LedgerEventDraft, earlier: set[str], local_ids: set[str], view: LedgerView
) -> list[str]:
    problems: list[str] = []
    for t in d.targets:
        if t == d.local_id:
            problems.append(f"target {t!r} is the event itself; remove it")
        elif t in earlier or view.is_visible(t):
            continue
        elif t in local_ids:
            problems.append(
                f"target {t!r} is a later local_id in this turn; "
                "list an event before any event that targets it"
            )
        else:
            problems.append(
                f"target {t!r} is not a visible ledger event or an earlier local_id "
                "in this turn; use an event ID shown in the ledger, such as 'e3'"
            )
    return problems


def _check_addressees(d: LedgerEventDraft, view: LedgerView) -> list[str]:
    return [
        f"addressed_to {a!r} is not a participant; use a label shown in the ledger, "
        "such as 'Panelist A'"
        for a in d.addressed_to
        if view.resolve_participant(a) is None
    ]


def _check_citations(d: LedgerEventDraft, view: LedgerView) -> list[str]:
    return [
        f"citation event_id {c.event_id!r} is not a visible ledger event"
        for c in d.citations
        if c.event_id is not None and not view.is_visible(c.event_id)
    ]


def _check_criterion(d: LedgerEventDraft, criteria: Mapping[str, Criterion]) -> list[str]:
    problems: list[str] = []
    if d.confidence is not None and not 0.0 <= d.confidence <= 1.0:
        problems.append(f"confidence {d.confidence} must be between 0 and 1")
    cid = d.criterion_id
    if cid is not None and cid not in criteria:
        return [*problems, f"criterion_id {cid!r} does not exist; use one of {sorted(criteria)}"]
    if d.kind not in ("stance", "decision"):
        return problems
    if cid is None:
        return [*problems, f"a {d.kind} needs a criterion_id; use one of {sorted(criteria)}"]
    scale = criteria[cid].scale
    if d.value is None:
        problems.append(
            f"a {d.kind} needs a value on the scale of {cid!r}: {_describe(criteria[cid])}"
        )
    elif not scale.contains(d.value):
        problems.append(
            f"value {d.value!r} is not on the scale of {cid!r}: {_describe(criteria[cid])}"
        )
    return problems


def _check_own_events(d: LedgerEventDraft, view: LedgerView, speaker: str) -> list[str]:
    if d.kind not in ("retract", "concession"):
        return []
    if not d.targets:
        return [f"a {d.kind} must target the event it applies to"]
    problems: list[str] = []
    for t in d.targets:
        if not view.is_visible(t):
            problems.append(f"a {d.kind} must target a committed ledger event, not {t!r}")
            continue
        ev = view.state.event(t)
        if d.kind == "retract" and ev.speaker != speaker:
            problems.append(f"you may retract only your own events; {t!r} is not yours")
        if d.kind == "concession" and not _challenges_speaker(view, t, speaker):
            problems.append(
                f"a concession must target a challenge or correction of one of your own "
                f"events; {t!r} is a {ev.kind} that does not target your events"
            )
    return problems


def _check_basis(d: LedgerEventDraft, view: LedgerView, speaker: str) -> list[str]:
    if d.kind != "stance" or d.criterion_id is None:
        return []
    previous = view.state.current_stance(speaker, d.criterion_id)
    if previous is None or previous.value == d.value:
        return []
    if any(_is_basis(view, t, speaker, previous.seq) for t in d.targets):
        return []
    return [
        f"your stance on {d.criterion_id!r} changes from {previous.value!r} to {d.value!r}, "
        f"so targets must include a trusted claim, evidence, challenge, correction or "
        f"ruling by another participant that is newer than your previous stance "
        f"{previous.event_id}. Stances never count as a basis. Cite that event in targets "
        f"or keep your previous value"
    ]


# Helpers


def _is_basis(view: LedgerView, event_id: str, speaker: str, after_seq: int) -> bool:
    if not view.is_visible(event_id):
        return False
    ev = view.state.event(event_id)
    return (
        ev.kind in BASIS_KINDS
        and ev.speaker != speaker
        and ev.seq > after_seq
        and view.state.is_trusted(event_id)
    )


def _challenges_speaker(view: LedgerView, event_id: str, speaker: str) -> bool:
    ev = view.state.event(event_id)
    if ev.kind not in ("challenge", "correction"):
        return False
    return any(t in view.state and view.state.event(t).speaker == speaker for t in ev.targets)


def _has_capability(spec: RunSpec, participant_id: str, capability: str) -> bool:
    return any(
        p.participant_id == participant_id and capability in p.capabilities
        for p in spec.participants
    )


def _describe(criterion: Criterion) -> str:
    scale = criterion.scale
    levels = scale.levels()
    if levels is not None:
        return f"one of {levels}"
    if scale.kind == "text":
        return "any string"
    return f"a number from {scale.min} to {scale.max}"
