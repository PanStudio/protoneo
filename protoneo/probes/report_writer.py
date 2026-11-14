"""The kernel policy for report ``write`` turns (§8.6, §10.2).

One turn writes every section a build needs, answering ``{sections: {<section_id>:
{body_md, citations}}}``, so the source and the record are sent once rather than once
per section. A single section, or a section the combined turn failed, is written alone
as ``{body_md, citations}``. ``interpret`` maps each section to one ``note`` draft
tagged ``report_section`` and the section ID, so the kernel validation, citation
verification and retry machinery of every other turn applies unchanged. Notes are never
appended to the run ledger; the builder copies them into the report sections.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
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
    "section_tokens",
    "sections_request",
    "strip_markers",
    "writer_batch_turn_id",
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
_PANEL_LABEL = re.compile(r"\bPanelists? [A-Z]{1,2}\b")


def placeholders(text: str) -> list[str]:
    """Placeholder text left in ``text``, such as ``xxx``, ``TODO``, ``TBD`` or ``??``."""
    return list(dict.fromkeys(m.group(0) for m in _PLACEHOLDER.finditer(text)))


def panel_labels(text: str) -> list[str]:
    """Anonymous panel labels such as ``Panelist B`` in ``text``.

    Labels are shuffled per viewer and a report's reader sees none of them, so in a
    report they name no one; the writer's view shows each seat's role beside its label."""
    return list(dict.fromkeys(m.group(0) for m in _PANEL_LABEL.finditer(text)))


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

_CITATIONS = """\
each {"span", "event", "quote"}. For a source passage set span to its marker without \
brackets (for example "s:12"), event to null, and quote the span word for word. For a ledger \
event set event to its ID (for example "e7"), span to null, and quote its text or leave quote \
empty."""

_INSTRUCTIONS = """\
Answer with one JSON object {{"body_md": "...", "citations": [...]}}.
- body_md: the section text in Markdown, at most {max_words} words, without a heading.
- citations: the evidence behind the text, {citations}
{rule}"""

_BATCH_INSTRUCTIONS = """\
Answer with one JSON object {{"sections": {{"<section id>": {{"body_md": "...", \
"citations": [...]}}}}}} with one entry for each of these sections: {ids}.
- body_md: that section's text in Markdown, within its word limit, without a heading.
- citations: the evidence behind that section's text, {citations}
{rule}"""

_BATCH_HEADING = "Write the report sections below, each within its word limit."


def batch_schema(sections: Sequence[SectionSpec]) -> dict[str, Any]:
    """The answer of a turn that writes ``sections``: one ``SCHEMA`` object per section."""
    ids = [s.section_id for s in sections]
    return {
        "type": "object",
        "properties": {
            "sections": {
                "type": "object",
                "properties": {sid: SCHEMA for sid in ids},
                "required": ids,
                "additionalProperties": False,
            }
        },
        "required": ["sections"],
        "additionalProperties": False,
    }


def writer_turn_id(run_id: str, build: int, index: int, writer_id: str, template_id: str) -> str:
    """Deterministic turn ID for section ``index`` of build ``build`` of a template."""
    return make_turn_id(run_id, WRITER_STEP_BASE + index, writer_id, f"write:{template_id}:{build}")


def writer_batch_turn_id(run_id: str, build: int, writer_id: str, template_id: str) -> str:
    """Deterministic turn ID for the turn that writes several sections of build ``build``."""
    return make_turn_id(run_id, WRITER_STEP_BASE, writer_id, f"write:{template_id}:{build}:all")


def section_request(
    turn_id: str, writer_id: str, section: SectionSpec, *, record: str, as_of_seq: int
) -> TurnRequest:
    """The ``write`` turn for one section. ``record`` is the rendered ``include`` content."""
    parts = [
        f'Write the report section "{section.title}" in at most {section.max_words} words.',
        section.instructions.strip(),
    ]
    return _write_request(turn_id, writer_id, parts, record, "this section", as_of_seq)


def sections_request(
    turn_id: str,
    writer_id: str,
    sections: Sequence[SectionSpec],
    *,
    record: str,
    as_of_seq: int,
) -> TurnRequest:
    """The ``write`` turn for several sections. ``record`` renders every selector they
    include, once; each section names the blocks it draws on."""
    parts = [_BATCH_HEADING]
    for s in sections:
        blocks = f" It draws on {', '.join(f'[{i}]' for i in s.include)}." if s.include else ""
        parts.append(
            f'Section "{s.section_id}", titled "{s.title}", in at most {s.max_words} words.'
            f"{blocks}\n{s.instructions.strip()}"
        )
    return _write_request(turn_id, writer_id, parts, record, "these sections", as_of_seq)


def _write_request(
    turn_id: str, writer_id: str, parts: list[str], record: str, what: str, as_of_seq: int
) -> TurnRequest:
    parts = [
        *parts,
        NO_NUMBERS_RULE,
        "Cite source spans or ledger events for every substantive statement.",
    ]
    if record.strip():
        parts.append(f"Record content for {what}:\n{record.strip()}")
    return TurnRequest(
        turn_id=turn_id, participant_id=writer_id, kind=TurnKind.WRITE, phase=REPORT_PHASE,
        round=0, visibility="open", as_of_seq=as_of_seq,
        instructions="\n\n".join(p for p in parts if p), protocol_path=REPORT_PHASE,
    )  # fmt: skip


def section_tokens(
    section_ids: Sequence[str], sink: Callable[[str, str], None] | None
) -> Callable[[str], None] | None:
    """Forward a write turn's streamed text to ``sink`` as ``(section_id, delta)``.

    A turn that writes several sections streams one JSON object; each delta goes to the
    section whose key the stream opened last."""
    if sink is None:
        return None
    keys = [(f'"{sid}"', sid) for sid in section_ids]
    state = {"current": section_ids[0], "tail": ""}

    def forward(text: str) -> None:
        window = state["tail"] + text
        found = max(((window.rfind(key), sid) for key, sid in keys), default=(-1, ""))
        if len(keys) > 1 and found[0] >= 0:
            state["current"] = found[1]
        state["tail"] = window[-max(len(k) for k, _ in keys) :]
        sink(state["current"], text)

    return forward


class ReportWriterPolicy(Policy):
    """Maps a write turn's answer to one ``note`` draft per section it writes."""

    name = "report_writer"
    version = "2"

    def __init__(self, *sections: SectionSpec) -> None:
        if not sections:
            raise ValueError("a write turn needs at least one section")
        self.sections = sections

    @property
    def _batch(self) -> bool:
        return len(self.sections) > 1

    def system_rules(self, participant: ParticipantSpec, spec: RunSpec) -> str:
        what = "sections" if self._batch else "one section"
        return (
            f"You write {what} of a report on a finished deliberation. The record is "
            f"authoritative. {NO_NUMBERS_RULE} Do not invent evidence."
        )

    def _schema(self) -> dict[str, Any]:
        return batch_schema(self.sections) if self._batch else SCHEMA

    def contract(
        self, req: TurnRequest, participant: ParticipantSpec, spec: RunSpec
    ) -> OutputContract:
        if self._batch:
            ids = ", ".join(f'"{s.section_id}"' for s in self.sections)
            text = _BATCH_INSTRUCTIONS.format(ids=ids, citations=_CITATIONS, rule=NO_NUMBERS_RULE)
        else:
            words = self.sections[0].max_words
            text = _INSTRUCTIONS.format(max_words=words, citations=_CITATIONS, rule=NO_NUMBERS_RULE)
        return OutputContract(schema=self._schema(), instructions=text)

    def interpret(
        self, req: TurnRequest, output: dict[str, Any], view: LedgerView, spec: RunSpec
    ) -> list[LedgerEventDraft]:
        errors = [e.message for e in Draft202012Validator(self._schema()).iter_errors(output)]
        if errors:
            raise ContractViolation([f"output: {m}" for m in errors])
        problems: list[str] = []
        if self._batch:
            items = [
                (s, output["sections"][s.section_id], f"sections.{s.section_id}.")
                for s in self.sections
            ]
        else:
            items = [(self.sections[0], output, "")]
        drafts = [
            _note(section, item, where, f"n{i}", problems)
            for i, (section, item, where) in enumerate(items, 1)
        ]
        if problems:
            raise ContractViolation(problems)
        return drafts


def _note(
    section: SectionSpec, item: dict[str, Any], where: str, local_id: str, problems: list[str]
) -> LedgerEventDraft:
    """One section's answer as a ``note`` draft; what is wrong with it goes to ``problems``."""
    body = strip_markers(str(item["body_md"])).strip()
    if not body:
        problems.append(f"{where}body_md is empty; write the section text")
    found = placeholders(body)
    if found:
        problems.append(
            f"{where}body_md holds placeholder text {found}; write the actual words from the "
            "record, or drop the statement if the record does not give them"
        )
    if labels := panel_labels(body):
        problems.append(
            f"{where}body_md names {labels}; the report's reader never sees panel labels, so "
            "name each panelist by the role the ledger shows beside the label"
        )
    words = len(body.split())
    if words > int(section.max_words * WORD_SLACK):
        problems.append(
            f"{where}body_md has {words} words; shorten it to at most {section.max_words}"
        )
    citations: list[Citation] = []
    for i, c in enumerate(item["citations"]):
        if not c["span"] and not c["event"]:
            problems.append(f"{where}citations[{i}] sets neither span nor event")
            continue
        if len(c["quote"]) > MAX_QUOTE:
            problems.append(
                f"{where}citations[{i}].quote is over {MAX_QUOTE} characters; shorten it"
            )
            continue
        citations.append(Citation(span_id=c["span"] or None, event_id=c["event"] or None,
                                  quote=c["quote"]))  # fmt: skip
    return LedgerEventDraft(
        local_id=local_id, kind="note", text=body, citations=citations,
        tags=[SECTION_TAG, section.section_id],
    )  # fmt: skip
