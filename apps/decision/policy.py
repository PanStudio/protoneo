"""DecisionPolicy: the kernel's GenericPolicy contracts with the decision domain's rules.

On top of ``GenericPolicy`` it adds three things:

- system rules naming the options and asking every figure to be checked against the
  whole record, appendices included, because decision records tend to hide scope there;
- claim tags restricted to ``TAGS`` so the ADR report can list costs and risks;
- no stances from advocates. An advocate argues an assigned option, so a stance from
  one would be advocacy counted as a vote. The contract does not offer ``stance`` and
  ``interpret`` rejects one if a model sends it anyway.
"""

from __future__ import annotations

import copy
from typing import Any

from protoneo.sdk import (
    ContractViolation,
    GenericPolicy,
    LedgerEventDraft,
    LedgerView,
    OutputContract,
    ParticipantSpec,
    RunSpec,
    TurnKind,
    TurnRequest,
)

__all__ = ["TAGS", "DecisionPolicy"]

TAGS = ("cost", "risk", "benefit", "requirement", "inconsistency")

_RULES = """\
You are on a panel that checks a decision record and the option it chooses.
Options: {options}.
- Check every figure the record relies on against the whole source, appendices and \
footnotes included. Note when a figure leaves out something a decision driver needs.
- Quote the source word for word in every citation.
- Tag each claim with one of: {tags}. Use "inconsistency" when two parts of the record \
disagree."""

_ADVOCATE = """
- You advocate option {option}. Argue with claims, evidence, challenges and answers. \
You do not take stances; the neutral panel votes."""


def _is_advocate(participant: ParticipantSpec) -> bool:
    return bool(participant.tags.get("advocate"))


def _options(spec: RunSpec) -> str:
    raw = spec.policy_params.get("options") or []
    return "; ".join(
        f"{o['option_id']} ({o['label']})" if o.get("label") else str(o["option_id"])
        for o in raw
    ) or "see the criteria"


class DecisionPolicy(GenericPolicy):
    name = "decision"
    version = "1"

    def system_rules(self, participant: ParticipantSpec, spec: RunSpec) -> str:
        rules = _RULES.format(options=_options(spec), tags=", ".join(TAGS))
        if _is_advocate(participant):
            rules += _ADVOCATE.format(option=participant.tags["advocate"])
        return rules

    def contract(
        self, req: TurnRequest, participant: ParticipantSpec, spec: RunSpec
    ) -> OutputContract:
        base = super().contract(req, participant, spec)
        schema = copy.deepcopy(base.schema_)
        event = schema["properties"]["events"]["items"]["properties"]
        event["tags"]["items"] = {"type": "string", "enum": list(TAGS)}
        if req.kind is TurnKind.RESPOND and _is_advocate(participant):
            event["kind"]["enum"] = [k for k in event["kind"]["enum"] if k != "stance"]
        instructions = base.instructions.replace(
            "- tags: short labels, or [].", f"- tags: claim tags from {', '.join(TAGS)}, or []."
        )
        return OutputContract(schema=schema, instructions=instructions)

    def interpret(
        self, req: TurnRequest, output: dict[str, Any], view: LedgerView, spec: RunSpec
    ) -> list[LedgerEventDraft]:
        drafts = super().interpret(req, output, view, spec)
        problems = [
            f"{d.local_id} (stance): advocates do not take stances; drop it"
            for d in drafts
            if d.kind == "stance" and _is_advocate(spec.participant(req.participant_id))
        ]
        problems += [
            f"{d.local_id} ({d.kind}): tag {t!r} is not one of {list(TAGS)}"
            for d in drafts
            for t in d.tags
            if t not in TAGS
        ]
        if problems:
            raise ContractViolation(problems)
        return drafts
