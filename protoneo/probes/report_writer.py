"""The kernel policy for report ``write`` turns (§8.6, §10.2).

The writer answers ``{body_md, citations}``. ``interpret`` maps that to one
``note`` draft tagged ``report_section``, so the kernel validation, citation
verification and retry machinery of every other turn applies unchanged. The
note is never appended to the run ledger; the builder copies it into the
report section.
"""

from __future__ import annotations

import re
from typing import Any

from jsonschema import Draft202012Validator

from protoneo.core.errors import ContractViolation
from protoneo.core.spec import Citation, ParticipantSpec, RunSpec
from protoneo.core.turns import TurnKind, TurnRequest, make_turn_id
from protoneo.ledger.types import LedgerEventDraft
from protoneo.ledger.views import LedgerView
from protoneo.policy.base import OutputContract, Policy
from protoneo.probes.report_types import SectionSpec

__all__ = [
    "NO_NUMBERS_RULE",
    "REPORT_PHASE",
    "SECTION_TAG",
    "ReportWriterPolicy",
    "section_request",
    "strip_markers",
    "writer_turn_id",
]

REPORT_PHASE = "report"
SECTION_TAG = "report_section"
WRITER_STEP_BASE = 10_000
"""Writer turn IDs use step indexes from here up, outside any protocol step."""
WORD_SLACK = 1.5
"""A body longer than ``max_words * WORD_SLACK`` is sent back for shortening."""
MAX_QUOTE = 600

NO_NUMBERS_RULE = (
    "Do not state scores, ratings or decisions yourself; they are inserted from the record."
)

_MARK = r"(?:s:\d+|e\d+|src_[0-9a-z]+:\d+)"
_MARKER = rf"[\[⟦(]\s*{_MARK}(?:\s*[,;]\s*{_MARK})*\s*[\]⟧)]"
_MARKERS = re.compile(rf"[ \t]*{_MARKER}(?:\s*[,;]\s*{_MARKER})*")
_PLACEHOLDER = re.compile(r"\b(?:[Xx]{3,}|TODO|TBD|FIXME)\b|\?{2,}")


def placeholders(text: str) -> list[str]:
    """Placeholder text left in ``text``, such as ``xxx``, ``TODO``, ``TBD`` or ``??``."""
    return list(dict.fromkeys(m.group(0) for m in _PLACEHOLDER.finditer(text)))


def strip_markers(text: str) -> str:
    """``text`` without inline span or event markers such as ``[s:12]`` or ``[e7], [s:3]``.

    Writers echo the prompt's markers into their prose although the evidence belongs in
    the citations, and a marker means nothing to a reader of the section."""
    return _MARKERS.sub("", text)


_NULLABLE = {"type": ["string", "null"]}
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "body_md": {"type": "string"},
        "citations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"span": _NULLABLE, "event": _NULLABLE, "quote": {"type": "string"}},
                "required": ["span", "event", "quote"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["body_md", "citations"],
    "additionalProperties": False,
}

_INSTRUCTIONS = """\
Answer with one JSON object {{"body_md": "...", "citations": [...]}}.
- body_md: the section text in Markdown, at most {max_words} words, without a heading.
- citations: the evidence behind the text, each {{"span", "event", "quote"}}. For a source \
passage set span to its marker without brackets (for example "s:12"), event to null, and quote \
the span word for word. For a ledger event set event to its ID (for example "e7"), span to null, \
and quote its text or leave quote empty.
{rule}"""


def writer_turn_id(run_id: str, build: int, index: int, writer_id: str, template_id: str) -> str:
    """Deterministic turn ID for section ``index`` of build ``build`` of a template."""
    return make_turn_id(run_id, WRITER_STEP_BASE + index, writer_id, f"write:{template_id}:{build}")


def section_request(
    turn_id: str, writer_id: str, section: SectionSpec, *, record: str, as_of_seq: int
) -> TurnRequest:
    """The ``write`` turn for one section. ``record`` is the rendered ``include`` content."""
    parts = [
        f'Write the report section "{section.title}" in at most {section.max_words} words.',
        section.instructions.strip(),
        NO_NUMBERS_RULE,
        "Cite source spans or ledger events for every substantive statement.",
    ]
    if record.strip():
        parts.append(f"Record content for this section:\n{record.strip()}")
    return TurnRequest(
        turn_id=turn_id, participant_id=writer_id, kind=TurnKind.WRITE, phase=REPORT_PHASE,
        round=0, visibility="open", as_of_seq=as_of_seq,
        instructions="\n\n".join(p for p in parts if p), protocol_path=REPORT_PHASE,
    )  # fmt: skip


class ReportWriterPolicy(Policy):
    """Maps ``{body_md, citations}`` to one ``note`` draft for one section."""

    name = "report_writer"
    version = "1"

    def __init__(self, section: SectionSpec) -> None:
        self.section = section

    def system_rules(self, participant: ParticipantSpec, spec: RunSpec) -> str:
        return (
            "You write one section of a report on a finished deliberation. The record is "
            f"authoritative. {NO_NUMBERS_RULE} Do not invent evidence."
        )

    def contract(
        self, req: TurnRequest, participant: ParticipantSpec, spec: RunSpec
    ) -> OutputContract:
        text = _INSTRUCTIONS.format(max_words=self.section.max_words, rule=NO_NUMBERS_RULE)
        return OutputContract(schema=SCHEMA, instructions=text)

    def interpret(
        self, req: TurnRequest, output: dict[str, Any], view: LedgerView, spec: RunSpec
    ) -> list[LedgerEventDraft]:
        errors = [e.message for e in Draft202012Validator(SCHEMA).iter_errors(output)]
        if errors:
            raise ContractViolation([f"output: {m}" for m in errors])
        body = strip_markers(str(output["body_md"])).strip()
        problems: list[str] = []
        if not body:
            problems.append("body_md is empty; write the section text")
        found = placeholders(body)
        if found:
            problems.append(
                f"body_md holds placeholder text {found}; write the actual words from the "
                "record, or drop the statement if the record does not give them"
            )
        words = len(body.split())
        limit = int(self.section.max_words * WORD_SLACK)
        if words > limit:
            problems.append(
                f"body_md has {words} words; shorten it to at most {self.section.max_words}"
            )
        citations: list[Citation] = []
        for i, c in enumerate(output["citations"]):
            if not c["span"] and not c["event"]:
                problems.append(f"citations[{i}] sets neither span nor event")
                continue
            if len(c["quote"]) > MAX_QUOTE:
                problems.append(f"citations[{i}].quote is over {MAX_QUOTE} characters; shorten it")
                continue
            citations.append(Citation(span_id=c["span"] or None, event_id=c["event"] or None,
                                      quote=c["quote"]))  # fmt: skip
        if problems:
            raise ContractViolation(problems)
        return [
            LedgerEventDraft(
                local_id="n1",
                kind="note",
                text=body,
                citations=citations,
                tags=[SECTION_TAG, self.section.section_id],
            )  # fmt: skip
        ]
