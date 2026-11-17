"""Output contracts of the review policy: JSON Schemas and per-turn instructions.

The schemas follow the strict ``response_format`` subset that GenericPolicy
uses: every object lists its ``properties``, marks all of them ``required``
and sets ``additionalProperties: false``. Optional values are nullable through
a type list. Scores are integers constrained by an ``enum`` of the scale
levels; the kernel still checks each value against its own criterion.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from protoneo.sdk import AgendaItem, Criterion, RunSpec, ScaleValue

__all__ = [
    "ACTION_TYPES",
    "CONCERN_KINDS",
    "DISPOSITIONS",
    "FIXABILITY",
    "LIMITING_KINDS",
    "MERIT_WORDS",
    "SEVERITY",
    "assess_instructions",
    "assess_schema",
    "chair_criteria",
    "concedable",
    "criteria_block",
    "graded",
    "merit_criterion",
    "respond_instructions",
    "respond_schema",
    "scored_criteria",
    "synthesize_instructions",
    "synthesize_schema",
    "value_schema",
]

SEVERITY = ("minor", "major", "critical")
FIXABILITY = ("easy", "moderate", "hard")
CONCERN_KINDS = ("error", "unsupported", "clarity", "scope", "extension", "access")
"""What a concern is, so each case keeps its own consequence:

- ``error``: the source states something its own evidence shows is wrong.
- ``unsupported``: an important claim the reported evidence does not establish.
- ``clarity``: a reporting gap the authors can answer from the work they already did.
- ``scope``: a real limit that should narrow how a conclusion is worded.
- ``extension``: an optional further study, design or feature. Never a weakness.
- ``access``: something the reviewer cannot determine from what it received.
"""
LIMITING_KINDS = ("error", "unsupported", "clarity", "scope")
"""Concern kinds that can limit a score and that the ledger records as weaknesses."""
DISPOSITIONS = ("resolved", "withdrawn", "merged", "uncertain", "optional")
ACTION_TYPES = (
    "challenge", "answer", "concession", "support", "correction", "evidence", "question",
    "claim", "retract",
)  # fmt: skip
OPEN_ACTION_TYPES = tuple(t for t in ACTION_TYPES if t != "concession")
POLARITY = ("strength", "weakness")
DISPUTED_BY = "disputed by "
"""Prefix of the moderated_debate agenda note on the speaker's own disputed claim. The note
lists the open challenges and corrections against that claim, which are exactly the events
the speaker may concede (§6.2 rule 2, §8.6 own-event rule)."""
CRUX_STATUS = ("resolved", "unresolved")

_STR: dict[str, Any] = {"type": "string"}
_IDS: dict[str, Any] = {"type": "array", "items": {"type": "string"}}


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _array(items: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": items}


_EVIDENCE = _array(_object({"span": _STR, "quote": _STR}))


def _json_type(value: ScaleValue) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "integer" if value.is_integer() else "number"
    return "string"


def value_schema(criteria: Sequence[Criterion]) -> dict[str, Any]:
    """A schema accepting every level of every criterion, as an enum when all are finite."""
    levels: list[ScaleValue] = []
    for c in criteria:
        found = c.scale.levels()
        if found is None:
            return {"type": ["number", "string", "boolean"]}
        levels += [v for v in found if not any(_same(v, x) for x in levels)]
    if not levels:
        return {"type": ["number", "string", "boolean"]}
    types = sorted({_json_type(v) for v in levels})
    return {"type": types[0] if len(types) == 1 else types, "enum": levels}


def _same(a: ScaleValue, b: ScaleValue) -> bool:
    return type(a) is type(b) and a == b


def _criterion_id(criteria: Sequence[Criterion]) -> dict[str, Any]:
    ids = [c.criterion_id for c in criteria]
    return {"type": "string", "enum": ids} if ids else dict(_STR)


def scored_criteria(spec: RunSpec, participant_id: str) -> list[Criterion]:
    """The criteria this participant scores: its seat's scope (D-38), or all when unscoped."""
    scope = spec.policy_params.get("seat_criteria", {}).get(participant_id)
    return [c for c in spec.criteria if scope is None or c.criterion_id in scope]


def chair_criteria(spec: RunSpec) -> list[Criterion]:
    return [c for c in spec.criteria if c.decision_rule == "chair"]


# Schemas


def graded(criterion: Criterion) -> bool:
    """True when a score on ``criterion`` sits between a level above and a level below."""
    return criterion.scale.kind in ("ordinal", "numeric")


MERIT_WORDS = ("merit", "overall", "recommendation")


def merit_criterion(criteria: Sequence[Criterion]) -> Criterion | None:
    """The graded criterion that states the overall recommendation, when one is named so.

    Only the judge's advisory verdict reads this; no score is set from it."""
    return next(
        (
            c for c in criteria
            if graded(c) and c.scale.levels()
            and any(w in f"{c.criterion_id} {c.title}".lower() for w in MERIT_WORDS)
        ),
        None,
    )  # fmt: skip


def assess_schema(criteria: Sequence[Criterion]) -> dict[str, Any]:
    score = _object(
        {
            "criterion_id": _criterion_id(criteria),
            # Before the value, so a constrained decoder commits to the evidence first.
            "decisive_concern": {"type": ["string", "null"]},
            "strongest_strength": {"type": ["string", "null"]},
            "value": value_schema(criteria),
            "confidence": {"type": "number"},
            "reason": _STR,
        }
    )
    concern = _object(
        {
            "text": _STR,
            "kind": {"type": "string", "enum": list(CONCERN_KINDS)},
            "claim": _STR,
            "severity": {"type": "string", "enum": list(SEVERITY)},
            "fixability": {"type": "string", "enum": list(FIXABILITY)},
            "remedy": _STR,
            "section": _STR,
            "evidence": _EVIDENCE,
        }
    )
    return _object(
        {
            "summary": _STR,
            "strengths": _array(_object({"text": _STR, "evidence": _EVIDENCE})),
            "concerns": _array(concern),
            "questions": _array(_object({"text": _STR})),
            "scores": _array(score),
        }
    )


def concedable(agenda: Sequence[AgendaItem]) -> list[str]:
    """Event IDs the speaker may concede: open challenges or corrections of their own claims.

    They come from the debate agenda's notes on the speaker's disputed claims, in agenda
    order without repeats. Without such notes nothing is concedable.
    """
    found: list[str] = []
    for item in agenda:
        if item.kind != "event" or not item.note.startswith(DISPUTED_BY):
            continue
        for ref in item.note.removeprefix(DISPUTED_BY).split(","):
            if ref.strip() and ref.strip() not in found:
                found.append(ref.strip())
    return found


def _action(types: Sequence[str], targets: dict[str, Any]) -> dict[str, Any]:
    return _object(
        {
            "type": {"type": "string", "enum": list(types)},
            "targets": targets,
            "addressed_to": _IDS,
            "text": _STR,
            "evidence": _EVIDENCE,
            "polarity": {"type": ["string", "null"], "enum": [*POLARITY, None]},
        }
    )


def respond_schema(
    criteria: Sequence[Criterion], concede: Sequence[str] | None = None
) -> dict[str, Any]:
    """The respond contract. With ``concede``, a concession may target only those IDs.

    Constrained decoding then cannot produce a concession of another panelist's claim or
    stance, which the kernel's own-event rule would reject and retry. ``None`` gives the
    unconstrained schema that ``interpret`` validates against for clearer messages.
    """
    if concede is None:
        return _respond_object(_action(ACTION_TYPES, _IDS), criteria)
    action = _action(OPEN_ACTION_TYPES, _IDS)
    if concede:
        targets = {"type": "array", "items": {"type": "string", "enum": list(concede)}}
        action = {"anyOf": [action, _action(["concession"], targets | {"minItems": 1})]}
    return _respond_object(action, criteria)


def _respond_object(action: dict[str, Any], criteria: Sequence[Criterion]) -> dict[str, Any]:
    update = _object(
        {
            "criterion_id": _criterion_id(criteria),
            "value": value_schema(criteria),
            "confidence": {"type": "number"},
            "reason": _STR,
            "basis": _IDS,
        }
    )
    return _object({"actions": _array(action), "score_updates": _array(update)})


def synthesize_schema(spec: RunSpec) -> dict[str, Any]:
    properties: dict[str, Any] = {
        "summary": _STR,
        "agreements": _array(_object({"text": _STR, "events": _IDS})),
        "cruxes": _array(
            _object(
                {
                    "text": _STR,
                    "events": _IDS,
                    "status": {"type": "string", "enum": list(CRUX_STATUS)},
                    "resolution": _STR,
                }
            )
        ),
        "dispositions": _array(
            _object(
                {
                    "events": _IDS,
                    "disposition": {"type": "string", "enum": list(DISPOSITIONS)},
                    "note": _STR,
                }
            )
        ),
        "revision_plan": _array(
            _object({"priority": {"type": "integer"}, "action": _STR, "events": _IDS})
        ),
    }
    chair = chair_criteria(spec)
    if chair:
        properties["decisions"] = _array(
            _object(
                {
                    "criterion_id": _criterion_id(chair),
                    "value": value_schema(chair),
                    "reason": _STR,
                    "events": _IDS,
                }
            )
        )
    return _object(properties)


# Instructions


def criteria_block(criteria: Sequence[Criterion]) -> str:
    """One line per criterion with its allowed values and their labels."""
    lines = []
    for c in criteria:
        levels = c.scale.levels()
        if levels is None:
            allowed = f"a number from {c.scale.min} to {c.scale.max}"
        else:
            parts = []
            for v in levels:
                label = c.scale.label_for(v)
                parts.append(f"{v} ({label})" if label and label != str(v) else str(v))
            allowed = ", ".join(parts)
        desc = f": {c.description}" if c.description else ""
        lines.append(f'- "{c.criterion_id}" ({c.title}{desc}) Values: {allowed}.')
    return "\n".join(lines) or "- (no criteria)"


_ASSESS = """\
Task: assess the source independently. You cannot see the other panelists yet. Judge the \
work that was submitted: its stated claims and the criteria below, not a different paper \
you would have written.
Answer with one JSON object with these fields, in this order:
- summary: two to four sentences on what the work claims and contributes, and what kind of \
contribution it is in its own positioning: a method, a system, an empirical or measurement \
study, operational experience, an integration, a dataset, or a mix.
- strengths: [{{"text", "evidence"}}]. Real strengths only; do not fill a quota. Each names \
where the paper shows it (a section, figure, table or number) and why it is useful: a \
difficult measurement, a careful negative result, a working integration and a released \
dataset are contributions too. Praise that would fit any paper does not count. A \
criticism is never a strength: put it under concerns.
- concerns: [{{"text", "kind", "claim", "severity", "fixability", "remedy", "section", \
"evidence"}}], each once, most consequential first. An empty list is right when nothing \
material is wrong.
  - kind says what the concern is. "error": the source states something its own evidence \
shows is wrong. "unsupported": an important claim the reported evidence does not \
establish. "clarity": a reporting gap the authors can answer from work they already did. \
"scope": a real limit that should narrow how a conclusion is worded. "extension": an \
optional further study, design, feature or baseline; it is never a weakness and never a \
condition for acceptance. "access": something you cannot determine from what you \
received, such as a value shown only in a figure.
  - claim: the submitted claim or criterion the concern affects, in a few words.
  - text: what the source says, why it does not hold or what it leaves open, and the \
consequence for that claim. Before calling a control, baseline, repetition, limitation or \
comparison missing, check the setup, captions, footnotes and stated scope. Say exactly \
which case holds: not reported, reported but insufficient for the stated conclusion, or \
not checkable with what you received.
  - severity: "critical" when the source's own evidence contradicts a central claim or \
cannot support it at all; "major" when a claim that matters for the contribution is not \
established as stated; otherwise "minor". An extension or access concern is "minor".
  - fixability: what a fix takes. "easy" is rewording or reporting what was already done; \
"moderate" is new analysis of existing data or results; "hard" is new experiments or a \
redesign. It describes revision effort, not merit.
  - remedy: the smallest change that would settle the concern: narrowing the claim, \
reporting an existing detail, an analysis, or an experiment only when the central claim \
needs it. Do not design the authors' next paper.
  - section names the part of the source to revise, such as "Evaluation".
- questions: [{{"text"}}], questions only the authors can answer. A question the source \
already answers is not a question.
- scores: exactly one entry per criterion listed below, and no others, as \
{{"criterion_id", "decisive_concern", "strongest_strength", "value", "confidence", \
"reason"}}. Your concerns are "c1", "c2", ... and your strengths "s1", "s2", ... in the \
order you listed them. The other criteria belong to other panelists.
  - decisive_concern: the concern that most limits the work on this criterion, or null \
when none does. It must be about what the criterion judges and of kind error, \
unsupported, clarity or scope. strongest_strength: the strength that most supports the \
score, or null.
  - value: read the level labels as conditions and take the level the work meets. A level \
below the top needs no flaw: a sound contribution of modest significance or narrow scope \
meets a lower label honestly. Judge this work alone; a middle level is a finding, not a \
default or a compromise.
  - confidence: a number from 0 to 1, how sure you are of the value.
  - reason: why the level fits better than the one above and the one below, in terms of \
the label, the decisive concern and the strongest strength.
Every evidence list holds {{"span": "s:<n>", "quote": "<exact words copied from the source>"}}.

Criteria:
{criteria}
"""

_RESPOND = """\
Task: respond to the agenda items addressed to you. Ledger event IDs such as "e12" and \
panelist labels such as "Panelist B" are shown in the ledger.
Answer with one JSON object {{"actions": [...], "score_updates": [...]}}.
- actions: each is {{"type", "targets", "addressed_to", "text", "evidence", "polarity"}}.
  - type: "answer" a question or challenge addressed to you; "challenge" or "correction" a \
claim you dispute, with evidence; "support" or "evidence" for another panelist's claim; \
"question"; "claim" for a new point; "retract" to withdraw one of your own events. \
Retract or concede a concern of yours as soon as the source answers it, and say so when \
another panelist's strength holds. Support adds weight only with new evidence: the same \
point repeated is not a second finding.
{concession}
  - targets: the event IDs the action responds to.
  - addressed_to: labels of the panelists who must reply, or [].
  - polarity: "strength" or "weakness" for a new claim, otherwise null.
- score_updates: only for criteria where your score changes, as {{"criterion_id", "value", \
"confidence", "reason", "basis"}}. basis lists event IDs of claims, evidence, challenges or \
corrections by other panelists that justify the change and are newer than your previous score \
on that criterion, which means a higher event number than that score's ID. Another panelist's \
score is never a basis. With no such basis, keep your score and leave score_updates empty.
Include at least one action or score update.

Criteria:
{criteria}
"""

_SYNTHESIZE = """\
Task: synthesize the panel's deliberation from the ledger. Do not review the source again.
Answer with one JSON object with these fields:
- summary: the central contribution, the evidence that decides the assessment in either \
direction, and the limitations that matter.
- agreements: [{{"text", "events"}}], points the panel agrees on, each with the event IDs \
that support it. Several seats raising the same point is one point, not more evidence.
- cruxes: [{{"text", "events", "status", "resolution"}}], every disagreement in the \
ledger. status is "unresolved" while the ledger leaves it open, including every criterion \
where current scores still differ widely and every claim with an open challenge or \
correction. events names the claims and challenges behind the disagreement, not only the \
scores. resolution explains how it was settled, or what would settle it.
- dispositions: [{{"events", "disposition", "note"}}], one per concern or question, \
grouping duplicates. Every major or critical concern must appear. disposition is \
"resolved" when the source or the debate answers it (say how), "withdrawn" when its \
author retracted it or the source refutes it, "merged" when another entry covers it (name \
which), "uncertain" when it stays open and could change the assessment, and "optional" for \
an extension or future study the work does not need. An answered or refuted concern does \
not survive because it was raised early.
- revision_plan: [{{"priority", "action", "events"}}], the revisions the assessment \
actually depends on, priority 1 first. Leave optional extensions out.
{decisions}
The kernel computes {computed} from the panel's stances; do not score the source yourself.

Criteria:
{criteria}
"""

_DECISIONS = """\
- decisions: exactly one per chair criterion ({ids}), as {{"criterion_id", "value", \
"reason", "events"}}, citing the events behind the decision.
"""


def assess_instructions(criteria: Sequence[Criterion], role: str = "") -> str:
    """The assess turn's task. ``role`` names the seat, so its points come from its remit:
    seats on one model with one source otherwise converge on the same list."""
    text = _ASSESS.format(criteria=criteria_block(criteria))
    if not role:
        return text
    lead, rest = text.split("\n", 1)
    return f"{lead}\n{_REMIT.format(role=role)}\n{rest}"


_REMIT = (
    "You are the panel's {role}. Your strengths and concerns come from the remit under "
    "YOUR ROLE; the other seats cover theirs. A point another remit owns is "
    "yours only when your remit gives evidence that seat would not see."
)


_CONCEDE = """\
  - "concession" accepts a challenge or correction against one of your own claims. This turn \
it may target only {ids}. To agree with another panelist's claim, use "support"."""
_NO_CONCEDE = """\
  - "concession" is not available this turn, because no open challenge or correction targets \
your claims. To agree with another panelist's claim, use "support"."""


def respond_instructions(criteria: Sequence[Criterion], concede: Sequence[str] = ()) -> str:
    concession = _CONCEDE.format(ids=", ".join(concede)) if concede else _NO_CONCEDE
    return _RESPOND.format(concession=concession, criteria=criteria_block(criteria))


def synthesize_instructions(spec: RunSpec) -> str:
    chair = chair_criteria(spec)
    decisions = (
        _DECISIONS.format(ids=", ".join(f'"{c.criterion_id}"' for c in chair)) if chair else ""
    )
    computed = "the decisions on all other criteria" if chair else "every criterion decision"
    return _SYNTHESIZE.format(
        decisions=decisions, computed=computed, criteria=criteria_block(spec.criteria)
    )
