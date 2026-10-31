"""The reference policy: one JSON Schema per turn kind that maps one-to-one onto drafts.

``GenericPolicy`` proves the kernel runs with no app installed, and serves as
a test double. Its schemas follow the strict ``response_format`` subset that
OpenAI-style servers (LM Studio, llama.cpp) accept: every object lists its
``properties``, marks all of them ``required`` and sets
``additionalProperties: false``. Optional fields are nullable through a type
list instead of being omitted.
"""

from __future__ import annotations

from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaError
from pydantic import ValidationError

from protoneo.core.errors import ContractViolation
from protoneo.core.spec import ParticipantSpec, RunSpec
from protoneo.core.turns import TurnKind, TurnRequest
from protoneo.ledger.types import LedgerEventDraft
from protoneo.ledger.views import LedgerView
from protoneo.policy.base import OutputContract, Policy
from protoneo.policy.validate import ALLOWED_KINDS, RULING_OUTCOMES

__all__ = ["GenericPolicy", "contract_kinds", "output_schema"]

_STRINGS: dict[str, Any] = {"type": "array", "items": {"type": "string"}}


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_CITATION = _object(
    {
        "span_id": {"type": ["string", "null"]},
        "event_id": {"type": ["string", "null"]},
        "quote": {"type": "string"},
    }
)
_OUTCOME = {"type": ["string", "null"], "enum": [*sorted(RULING_OUTCOMES), None]}
_AGENDA_ITEM = _object(
    {
        "participant": {"type": "string"},
        "kind": {"type": "string", "enum": ["event", "criterion"]},
        "ref": {"type": "string"},
        "note": {"type": "string"},
    }
)


def _ext(turn: TurnKind) -> dict[str, Any]:
    """``ext`` fields the kernel reads: a ruling's outcome, and a moderator's agenda."""
    fields: dict[str, Any] = {"outcome": _OUTCOME}
    if turn is TurnKind.MODERATE:
        fields["agenda"] = {"type": ["array", "null"], "items": _AGENDA_ITEM}
    return _object(fields)


def contract_kinds(req: TurnRequest, spec: RunSpec) -> list[str]:
    """Event kinds the contract offers: the allowed kinds, minus decisions nobody may make."""
    kinds = set(ALLOWED_KINDS[req.kind])
    if req.kind is TurnKind.SYNTHESIZE and not any(
        c.decision_rule == "chair" for c in spec.criteria
    ):
        kinds.discard("decision")
    return sorted(kinds)


def output_schema(
    kinds: list[str], criterion_ids: list[str], turn: TurnKind = TurnKind.RESPOND
) -> dict[str, Any]:
    """The turn output schema: ``{"events": [...]}`` with one item per draft."""
    criterion: dict[str, Any] = {"type": ["string", "null"]}
    if criterion_ids:
        criterion["enum"] = [*criterion_ids, None]
    event = _object(
        {
            "local_id": {"type": "string"},
            "kind": {"type": "string", "enum": kinds},
            "targets": _STRINGS,
            "addressed_to": _STRINGS,
            "criterion_id": criterion,
            "text": {"type": "string"},
            "value": {"type": ["number", "string", "boolean", "null"]},
            "confidence": {"type": ["number", "null"]},
            "citations": {"type": "array", "items": _CITATION},
            "tags": _STRINGS,
            "ext": _ext(turn),
        }
    )
    return _object({"events": {"type": "array", "items": event}})


_INSTRUCTIONS = """\
Answer with one JSON object {{"events": [...]}}. Each event has every field below.
- local_id: a short ID unique in this answer, such as "c1".
- kind: one of {kinds}.
- targets: IDs of the events this event responds to. Use ledger event IDs such as "e3", \
or the local_id of an event listed earlier in this answer.
- addressed_to: labels of the participants this event is for, such as "Panelist A".
- criterion_id: the criterion a stance or decision is about, otherwise null.
- text: the content of the event.
- value: for a stance or decision, a value on the criterion's scale, otherwise null.
- confidence: a number from 0 to 1 for a stance, otherwise null.
- citations: evidence as {{"span_id", "event_id", "quote"}}. Quote the source span word for word.
- tags: short labels, or [].
- ext: {{"outcome"}} is "upheld", "overturned" or "unresolved" for a ruling, otherwise null.{ext}
"""
_AGENDA_LINE = """
  In a moderate turn ext also has "agenda": for the agenda note, a list of \
{"participant", "kind", "ref", "note"} where participant is a label such as "Panelist A", \
kind is "event" or "criterion" and ref is an event ID or a criterion ID; otherwise null."""


class GenericPolicy(Policy):
    """Reference policy with a one-to-one mapping from contract output to drafts."""

    name = "generic"
    version = "1"

    def contract(
        self, req: TurnRequest, participant: ParticipantSpec, spec: RunSpec
    ) -> OutputContract:
        kinds = contract_kinds(req, spec)
        schema = output_schema(kinds, [c.criterion_id for c in spec.criteria], req.kind)
        ext = _AGENDA_LINE if req.kind is TurnKind.MODERATE else ""
        return OutputContract(
            schema=schema, instructions=_INSTRUCTIONS.format(kinds=", ".join(kinds), ext=ext)
        )

    def interpret(
        self, req: TurnRequest, output: dict[str, Any], view: LedgerView, spec: RunSpec
    ) -> list[LedgerEventDraft]:
        schema = output_schema(
            contract_kinds(req, spec), [c.criterion_id for c in spec.criteria], req.kind
        )
        errors = sorted(
            Draft202012Validator(schema).iter_errors(output), key=lambda e: list(e.absolute_path)
        )
        if errors:
            raise ContractViolation([_schema_message(e) for e in errors])
        drafts: list[LedgerEventDraft] = []
        problems: list[str] = []
        for i, item in enumerate(output["events"]):
            try:
                drafts.append(_draft(item))
            except ValidationError as exc:
                problems += [f"events[{i}].{_loc(e['loc'])}: {e['msg']}" for e in exc.errors()]
        if problems:
            raise ContractViolation(problems)
        return drafts


def _draft(item: dict[str, Any]) -> LedgerEventDraft:
    ext = {k: v for k, v in item["ext"].items() if v is not None}
    fields = {k: v for k, v in item.items() if k != "ext"}
    return LedgerEventDraft.model_validate({**fields, "ext": ext})


def _schema_message(error: SchemaError) -> str:
    path = "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in error.absolute_path)
    return f"output{path}: {error.message}"


def _loc(loc: tuple[int | str, ...]) -> str:
    return ".".join(str(p) for p in loc)
