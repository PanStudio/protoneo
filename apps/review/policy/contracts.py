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
    "CEILING",
    "MERIT_WORDS",
    "FIXABILITY",
    "SEVERITY",
    "assess_instructions",
    "assess_schema",
    "chair_criteria",
    "capped",
    "ceiling",
    "concedable",
    "criteria_block",
    "graded",
    "respond_instructions",
    "respond_schema",
    "scored_criteria",
    "synthesize_instructions",
    "synthesize_schema",
    "value_schema",
]

SEVERITY = ("minor", "major", "critical")
FIXABILITY = ("easy", "moderate", "hard")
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
    """True when a score on ``criterion`` sits between a level above and a level below.

    Such a score must name the weakness that keeps it from the level above; a yes/no or
    unordered criterion need not.
    """
    return criterion.scale.kind in ("ordinal", "numeric")


MERIT_WORDS = ("merit", "overall")


def capped(criterion: Criterion) -> bool:
    """True for a graded criterion named for overall merit, which its decisive weakness caps.

    Fixability says what a revision would take, so it bounds a judgment of the work as a
    whole; a flaw in how claims are tested says nothing about topic fit or writing. A score
    on it above the bottom must also name the strength that keeps it from the level below.
    """
    return graded(criterion) and any(w in criterion.criterion_id for w in MERIT_WORDS)


CEILING = {
    ("critical", "hard"): 0.0,
    ("major", "hard"): 0.25,
    ("critical", "moderate"): 0.5,
    ("major", "moderate"): 0.5,
}
"""The highest position on a capped scale that a decisive weakness of each severity and
fixability allows. One that sinks a central claim and needs work that could change the
conclusions keeps a score at the bottom; a major one needing such work keeps it in the
lowest quarter; one needing work that would not change them keeps it at most middling."""


def ceiling(criterion: Criterion, severity: str | None, fixability: str | None) -> Any:
    """The highest score a decisive weakness of this severity and fixability allows, if any."""
    position = CEILING.get((str(severity), str(fixability))) if capped(criterion) else None
    return None if position is None else criterion.scale.denormalize(position)


def assess_schema(criteria: Sequence[Criterion]) -> dict[str, Any]:
    score = _object(
        {
            "criterion_id": _criterion_id(criteria),
            # Before the value, so a constrained decoder commits to the evidence first.
            "decisive_weakness": {"type": ["string", "null"]},
            "strongest_strength": {"type": ["string", "null"]},
            "value": value_schema(criteria),
            "confidence": {"type": "number"},
            "reason": _STR,
        }
    )
    weakness = _object(
        {
            "text": _STR,
            "severity": {"type": "string", "enum": list(SEVERITY)},
            "fixability": {"type": "string", "enum": list(FIXABILITY)},
            "section": _STR,
            "evidence": _EVIDENCE,
        }
    )
    return _object(
        {
            "strongest_reason_to_reject": _object(
                {
                    "text": _STR,
                    "severity": weakness["properties"]["severity"],
                    "fixability": weakness["properties"]["fixability"],
                    "evidence": _EVIDENCE,
                }
            ),
            "summary": _STR,
            "strengths": _array(_object({"text": _STR, "evidence": _EVIDENCE})),
            "weaknesses": _array(weakness),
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
Task: assess the source independently. You cannot see the other panelists yet.
Answer with one JSON object with these fields, in this order:
- strongest_reason_to_reject: {{"text", "severity", "fixability", "evidence"}}. Before \
anything else, make the strongest case for rejecting this work, with at least one exact \
quote. A reason that fits any paper does not count. The case must be true of the paper: \
where the paper reports results for a claim, say why they fall short rather than that \
there are none. severity and fixability are as for weaknesses below; if the case fails \
to hold, call it minor. It is recorded as your first weakness, "r1".
- summary: two to four sentences on what the work claims and contributes.
- strengths: [{{"text", "evidence"}}]. Real strengths only; do not fill a quota. Each \
names where the paper shows it (a section, figure, table or number) and what it shows \
there. Praise that would fit any paper, such as clear writing or thorough related work, \
does not count. A criticism is never a strength, even of a result you also praise: put it \
under weaknesses.
- weaknesses: your other weaknesses, each once, as [{{"text", "severity", "fixability", \
"section", "evidence"}}]. Do not restate r1 here in other words: a weakness about the \
same claim and the same evidence as r1 is r1. An empty list is right when r1 is your only \
weakness. Each names where the paper falls short (a section, figure, \
table or number) and what would settle it; a request that names no experiment, baseline \
or analysis does not count. Keep each number's scope: the workload, setting and baseline \
it holds for. \
severity is "minor", "major" or "critical". critical means the source's own evidence \
contradicts a central claim or cannot support it at all, so the claim does not stand as \
submitted; a weakness that may undermine a claim, or leaves it untested in some setting, is \
major. fixability says what a fix takes: "easy" is text edits, "moderate" is new \
analysis or experiments that would not change the conclusions, "hard" is new experiments, \
baselines or a redesign that could change them. section names the part of the source to \
revise, such as "Evaluation".
- questions: [{{"text"}}], questions the authors should answer.
- scores: exactly one entry per criterion listed below, and no others, as \
{{"criterion_id", "decisive_weakness", "strongest_strength", "value", "confidence", \
"reason"}}. Your reject case is "r1", your weaknesses are "w1", "w2", ... and your strengths \
"s1", "s2", ... in the order you listed them. The other criteria belong to other panelists.
  - decisive_weakness: the reject case or weakness that most limits the work on this \
criterion. strongest_strength: the strength that most supports it. Each must be about what \
the criterion judges: a flaw in how claims are tested does not limit how well the work fits \
a topic list or how clearly it is written. If none of your weaknesses is about this \
criterion and its score is below the top, list one that is. Leave one null only for a score \
at the top or the bottom of the scale, or on a yes/no criterion.
  - value: read the level labels as conditions and take the level that these two events \
meet. Where a label asks for new insights or contributions, the strongest strength must show \
one; careful execution alone is not an insight. A middle level is a finding, not a default.
{cap_rule}  - confidence: a number from 0 to 1.
  - reason: why the decisive weakness keeps the score below the next level up, and why the \
strongest strength keeps it above the next level down.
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
"question"; "claim" for a new point; "retract" to withdraw one of your own events.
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
- summary: the central contribution and the concerns that matter for the decision.
- agreements: [{{"text", "events"}}], points the panel agrees on, each with the event IDs \
that support it.
- cruxes: [{{"text", "events", "status", "resolution"}}], every disagreement in the \
ledger. status is "unresolved" while the ledger leaves it open, including every criterion \
where current scores still differ widely and every claim with an open challenge or \
correction. events names the claims and challenges behind the disagreement, not only the \
scores. resolution explains how it was settled, or what would settle it.
- revision_plan: [{{"priority", "action", "events"}}], concrete actions, priority 1 first.
{decisions}
The kernel computes {computed} from the panel's stances; do not score the source yourself.

Criteria:
{criteria}
"""

_DECISIONS = """\
- decisions: exactly one per chair criterion ({ids}), as {{"criterion_id", "value", \
"reason", "events"}}, citing the events behind the decision.
"""


_CAP_RULE = """\
  - On a criterion listed under Caps, a decisive weakness from your weaknesses (w1, w2, \
...) caps the value by its severity and fixability, as listed there. A higher value is \
lowered to the cap, so rate severity and fixability for what the weakness is, not for the \
score you want. Your reject case argues one side, so it sets no cap: when it is decisive, \
weigh it against your strongest strength and give the level both of them meet.
"""


def assess_instructions(criteria: Sequence[Criterion], role: str = "") -> str:
    """The assess turn's task. ``role`` names the seat, so its points come from its remit:
    seats on one model with one source otherwise converge on the same list."""
    caps = [
        f'- "{c.criterion_id}": a critical decisive weakness (w1, w2, ...) that is hard to fix '
        f"allows at most {ceiling(c, 'critical', 'hard')!r}; a major one that is hard to fix, "
        f"at most {ceiling(c, 'major', 'hard')!r}; a major or critical one that is moderate "
        f"to fix, at most {ceiling(c, 'major', 'moderate')!r}."
        for c in criteria
        if capped(c)
    ]
    block = criteria_block(criteria)
    if caps:
        block += "\n\nCaps:\n" + "\n".join(caps)
    text = _ASSESS.format(criteria=block, cap_rule=_CAP_RULE if caps else "")
    if not role:
        return text
    lead, rest = text.split("\n", 1)
    return f"{lead}\n{_REMIT.format(role=role)}\n{rest}"


_REMIT = (
    "You are the panel's {role}. Your reject case, strengths and weaknesses come from the "
    "remit under YOUR ROLE; the other seats cover theirs. A point another remit owns is "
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
