"""Report builder: audience-specific reports whose numbers come from the record (§10.2, I-10).

``ReportBuilder.build`` loads a finished run, resolves every binding from the
ledger and the metrics, then runs one ``write`` turn for all the sections it
writes, so the source and the record are sent once. If that turn fails, each
section gets its own turn, all at once. Sections commit in template order, each
in one transaction with any turn rows not yet committed, their prompt and
transcript artifacts, a new report revision (status ``building``) and a
``report_section_done`` event. A last revision carries the final status and
``report_completed``. A failed section stays in the report, marked ``failed``
with an explanation.

Writer notes never enter the run ledger. The reports table has no column for
sections, so each revision stores its template and sections as a JSON
artifact referenced by an HTML comment on the last line of the Markdown body.

``ReportBuilder.edit`` records a human revision. Every edited structured path
and every edited section (``sections.<section_id>``) becomes protected, and
later builds copy protected values instead of regenerating them (rule 9).
"""

from __future__ import annotations

import asyncio
import copy
import json
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from protoneo.core.clock import now_iso
from protoneo.core.errors import NotFound, ValidationFailed
from protoneo.core.events import REPORT_COMPLETED, REPORT_SECTION_DONE
from protoneo.core.spec import ParticipantSpec, RunSpec, Span
from protoneo.core.turns import TurnRequest
from protoneo.ledger.reducer import reduce
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEvent
from protoneo.llm.gateway import LLMGateway
from protoneo.participants.executor import TurnContext, TurnExecutor
from protoneo.participants.outcome import TurnOutcome
from protoneo.probes.metrics import RunMetrics, compute_metrics, deliberation_only
from protoneo.probes.report_bindings import (
    overlay_paths,
    refresh_labels,
    render_selectors,
    resolve_bindings,
    set_path,
)
from protoneo.probes.report_render import render_report_markdown
from protoneo.probes.report_types import (
    Report,
    ReportSection,
    ReportStatus,
    ReportTemplate,
    SectionSpec,
)
from protoneo.probes.report_writer import (
    ReportWriterPolicy,
    section_request,
    section_tokens,
    sections_request,
    writer_batch_turn_id,
    writer_turn_id,
)
from protoneo.sources.verify import event_verification
from protoneo.store import EventRow, LedgerRow, ReportRow, Store, TurnRow, Tx
from protoneo.tools.registry import ToolRegistry

__all__ = ["ReportBuilder", "ledger_event"]

SECTION_PREFIX = "sections."
_STATE_MARK = "<!-- protoneo:report-state {} -->"
INTERRUPTED = "interrupted"
RESUMABLE = frozenset({"failed", "partial"})
"""Revision statuses whose finished sections a rebuild keeps."""
"""The error of a report whose build was cut off by a server stop."""
_STATE_RE = re.compile(r"\n?<!-- protoneo:report-state ([0-9a-f]{64}) -->\s*$")

EventCallback = Callable[[EventRow], None]
TokenCallback = Callable[[str, str], None]
"""Receives ``(section_id, text_delta)`` while a section is written."""


def ledger_event(row: LedgerRow) -> LedgerEvent:
    """A stored ledger row as a ``LedgerEvent`` (``local_id`` is the event ID)."""
    return LedgerEvent.model_validate(
        {
            "local_id": row.event_id, "kind": row.kind, "targets": row.targets,
            "addressed_to": row.addressed_to, "criterion_id": row.criterion_id,
            "text": row.text, "value": row.value, "confidence": row.confidence,
            "citations": row.citations, "tags": row.tags, "ext": row.ext,
            "run_id": row.run_id, "seq": row.seq, "event_id": row.event_id,
            "turn_id": row.turn_id, "speaker": row.speaker,
            "verification": row.verification, "created_at": row.created_at,
        }
    )  # fmt: skip


@dataclass(frozen=True)
class _Record:
    run_id: str
    spec: RunSpec
    state: LedgerState
    metrics: RunMetrics


@dataclass(frozen=True)
class _Revision:
    """What one committed revision holds, before the store assigns its number."""

    template: ReportTemplate
    status: ReportStatus
    sections: list[ReportSection]
    structured: dict[str, Any]
    protected: list[str]
    edited_by: str | None = None
    error: str | None = None


class ReportBuilder:
    """Builds and edits reports for finished runs. Construct once and reuse."""

    def __init__(self, store: Store, llm: LLMGateway, tools: ToolRegistry) -> None:
        self._store = store
        self._llm = llm
        self._tools = tools
        self._executor = TurnExecutor(llm)

    async def get(self, report_id: str) -> Report:
        """One stored revision by id."""
        row = await self._store.reports.get(report_id)
        if row is None:
            raise NotFound(f"report {report_id!r} not found")
        return (await self._from_row(row))[0]

    async def latest(self, run_id: str, template_id: str) -> Report | None:
        loaded = await self._load(run_id, template_id)
        return None if loaded is None else loaded[0]

    async def latest_for_run(self, run_id: str) -> list[Report]:
        """The latest revision of every template reported on the run."""
        return [
            (await self._from_row(r))[0] for r in await self._store.reports.latest_for_run(run_id)
        ]

    async def build(
        self,
        run_id: str,
        template: ReportTemplate,
        *,
        spans: list[Span],
        on_event: EventCallback | None = None,
        on_token: TokenCallback | None = None,
        keep: Collection[str] = (),
    ) -> Report:
        """Resolve bindings, write the sections, and return the final revision. Sections in
        ``keep`` are carried from the previous revision unchanged, so a targeted repair
        rewrites only the sections it names."""
        record = await self._record(run_id)
        prev = await self._load(run_id, template.template_id)
        previous = prev[0] if prev is not None else None
        protected = list(previous.protected_fields) if previous is not None else []
        structured = resolve_bindings(template.bindings, record.state, record.spec, record.metrics)
        if previous is not None:
            fields = [p for p in protected if not p.startswith(SECTION_PREFIX)]
            structured = overlay_paths(structured, previous.structured, fields)
            refresh_labels(structured, template.bindings, record.spec)
        build_no = previous.revision + 1 if previous is not None else 1
        sections: list[ReportSection] = []
        try:
            await self._write_sections(
                record, template, (previous, [*protected, *(SECTION_PREFIX + k for k in keep)],
                                   structured),
                build_no, spans, sections, (on_event, on_token),
            )  # fmt: skip
        except asyncio.CancelledError:
            # Cancellation is a persisted terminal result, including graceful
            # shutdown. Do not leave clients waiting for the next restart.
            await asyncio.shield(
                self._fail(
                    record,
                    _Revision(
                        template, "failed", sections, structured, protected, error=INTERRUPTED
                    ),
                    None,
                )
            )
            raise
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            await self._fail(record, _Revision(
                template, "failed", sections, structured, protected, error=error
            ), on_event)  # fmt: skip
            raise
        failed = [s.section_id for s in sections if s.status == "failed"]
        status: ReportStatus = "partial" if failed else "completed"
        rev = _Revision(template, status, sections, structured, protected)
        done = {"template_id": template.template_id, "status": status, "failed": failed}
        return await self._commit(record, rev, [], [(REPORT_COMPLETED, done)], on_event)

    async def fail_interrupted(self, on_event: EventCallback | None = None) -> list[Report]:
        """Mark every report left ``building`` by a stopped process ``failed`` (``interrupted``).

        Call this at startup, before anything builds, so a client can offer a rebuild.
        """
        failed: list[Report] = []
        for row in await self._store.reports.latest_with_status("building"):
            report, template = await self._from_row(row)
            record = await self._record(row.run_id)
            rev = _Revision(
                template, "failed", report.sections, report.structured,
                report.protected_fields, error=INTERRUPTED,
            )  # fmt: skip
            failed.append(await self._fail(record, rev, on_event))
        return failed

    async def _fail(
        self, record: _Record, rev: _Revision, on_event: EventCallback | None
    ) -> Report:
        done = {
            "template_id": rev.template.template_id, "status": "failed", "error": rev.error,
            "failed": [s.section_id for s in rev.sections if s.status == "failed"],
        }  # fmt: skip
        return await self._commit(record, rev, [], [(REPORT_COMPLETED, done)], on_event)

    async def _write_sections(
        self,
        record: _Record,
        template: ReportTemplate,
        prior: tuple[Report | None, list[str], dict[str, Any]],
        build_no: int,
        spans: list[Span],
        sections: list[ReportSection],
        sinks: tuple[EventCallback | None, TokenCallback | None],
    ) -> None:
        """Write or keep each section, committing a ``building`` revision after each.

        A section a person edited is always kept. After a ``failed`` or ``partial``
        revision, a section that finished is kept too, so a rebuild resumes the
        report instead of paying for every section again. Sections read only the
        record, so one turn writes them all; if it fails, each is written alone, all
        at once. They are committed in template order, and a build that stops cancels
        the writes still running.
        """
        previous, protected, structured = prior
        on_event, on_token = sinks
        resume = previous is not None and previous.status in RESUMABLE
        kept: dict[str, ReportSection] = {}
        todo: list[tuple[int, SectionSpec]] = []
        for index, sec in enumerate(template.sections):
            old = previous.section(sec.section_id) if previous is not None else None
            if old is not None and (
                SECTION_PREFIX + sec.section_id in protected or (resume and old.status == "done")
            ):
                kept[sec.section_id] = old.model_copy(update={"title": sec.title})
            else:
                todo.append((index, sec))
        written: dict[str, ReportSection] = {}
        turns: list[TurnOutcome] = []
        if len(todo) > 1:
            written, batch = await self._write_all(
                record, template, [s for _, s in todo], build_no, spans, on_token
            )
            turns.append(batch)
        writes = {
            sec.section_id: asyncio.create_task(
                self._write(record, template, sec, index, build_no, spans, on_token)
            )
            for index, sec in todo
            if sec.section_id not in written
        }
        try:
            for index, sec in enumerate(template.sections):
                if sec.section_id in kept:
                    section = kept[sec.section_id]
                elif sec.section_id in written:
                    section = written[sec.section_id]
                else:
                    section, outcome = await writes[sec.section_id]
                    turns.append(outcome)
                sections.append(section)
                rev = _Revision(template, "building", list(sections), structured, protected)
                data = _section_event(template, section, index)
                await self._commit(record, rev, turns, [(REPORT_SECTION_DONE, data)], on_event)
                turns = []
        finally:
            for task in writes.values():
                task.cancel()
            await asyncio.gather(*writes.values(), return_exceptions=True)

    async def edit(
        self,
        run_id: str,
        template_id: str,
        *,
        structured_updates: Mapping[str, Any],
        section_updates: Mapping[str, str],
        edited_by: str,
    ) -> Report:
        """A human revision. Edited paths and sections become protected from regeneration."""
        loaded = await self._load(run_id, template_id)
        if loaded is None:
            raise NotFound(f"no report {template_id!r} for run {run_id!r}")
        report, template = loaded
        bound = [b.field for b in template.bindings]
        errors = [
            f"{path!r} is not a bound field; use one of {bound}"
            for path in structured_updates
            if not any(path == f or path.startswith(f + ".") for f in bound)
        ]
        errors += [
            f"section {sid!r} is not in the report" for sid in section_updates
            if report.section(sid) is None
        ]  # fmt: skip
        if errors:
            raise ValidationFailed(errors=errors)
        record = await self._record(run_id)
        structured = copy.deepcopy(report.structured)
        for path, value in structured_updates.items():
            set_path(structured, path, value)
        refresh_labels(structured, template.bindings, record.spec)
        sections = [
            s if s.section_id not in section_updates else _edited(s, section_updates[s.section_id])
            for s in report.sections
        ]
        edited = [*structured_updates, *(SECTION_PREFIX + sid for sid in section_updates)]
        protected = list(dict.fromkeys([*report.protected_fields, *edited]))
        rev = _Revision(template, "edited", sections, structured, protected, edited_by)
        return await self._commit(record, rev, [], [], None)

    # Loading

    async def _record(self, run_id: str) -> _Record:
        run = await self._store.runs.get(run_id)
        if run is None:
            raise NotFound(f"run {run_id!r} not found")
        spec = RunSpec.model_validate(run.spec)
        adjudicators = [
            p.participant_id for p in spec.participants if "adjudicate" in p.capabilities
        ]
        rows = await self._store.ledger.read(run_id)
        state = reduce((ledger_event(r) for r in rows), adjudicators=adjudicators)
        state, turns = deliberation_only(state, await self._store.turns.list_for_run(run_id))
        families = {
            p.model: self._llm.capabilities(p.model).family for p in spec.participants if p.model
        }
        metrics = compute_metrics(state, turns, spec, families=families)
        return _Record(run_id, spec, state, metrics)

    async def _load(self, run_id: str, template_id: str) -> tuple[Report, ReportTemplate] | None:
        row = await self._store.reports.latest(run_id, template_id)
        return None if row is None else await self._from_row(row)

    async def _from_row(self, row: ReportRow) -> tuple[Report, ReportTemplate]:
        match = _STATE_RE.search(row.body)
        if match is None:
            raise ValidationFailed(f"report {row.report_id} has no stored section state")
        saved = json.loads(await self._store.artifacts.get_text(match.group(1)))
        template = ReportTemplate.model_validate(saved["template"])
        sections = [ReportSection.model_validate(s) for s in saved["sections"]]
        report = _report(row, sections, row.body[: match.start()])
        return report.model_copy(update={"error": saved.get("error")}), template

    # Writing

    async def _write(
        self,
        record: _Record,
        template: ReportTemplate,
        section: SectionSpec,
        index: int,
        build_no: int,
        spans: list[Span],
        on_token: TokenCallback | None,
    ) -> tuple[ReportSection, TurnOutcome]:
        writer = template.writer
        spec = _with_writer(record.spec, writer)
        turn_id = writer_turn_id(
            record.run_id, build_no, index, writer.participant_id, template.template_id
        )
        req = section_request(
            turn_id, writer.participant_id, section,
            record=render_selectors(section.include, record.state, spec),
            as_of_seq=record.state.seq,
        )  # fmt: skip
        outcome = await self._run_writer(record, spec, req, [section], spans, on_token)
        return _section_from(section, outcome), outcome

    async def _write_all(
        self,
        record: _Record,
        template: ReportTemplate,
        todo: list[SectionSpec],
        build_no: int,
        spans: list[Span],
        on_token: TokenCallback | None,
    ) -> tuple[dict[str, ReportSection], TurnOutcome]:
        """Write ``todo`` in one turn: every section by ID, or none if the turn failed."""
        writer = template.writer
        spec = _with_writer(record.spec, writer)
        turn_id = writer_batch_turn_id(
            record.run_id, build_no, writer.participant_id, template.template_id
        )
        selectors = list(dict.fromkeys(i for sec in todo for i in sec.include))
        req = sections_request(
            turn_id, writer.participant_id, todo,
            record=render_selectors(selectors, record.state, spec), as_of_seq=record.state.seq,
        )  # fmt: skip
        outcome = await self._run_writer(record, spec, req, todo, spans, on_token)
        if outcome.status != "accepted":
            return {}, outcome
        return {sec.section_id: _section_from(sec, outcome) for sec in todo}, outcome

    async def _run_writer(
        self,
        record: _Record,
        spec: RunSpec,
        req: TurnRequest,
        sections: list[SectionSpec],
        spans: list[Span],
        on_token: TokenCallback | None,
    ) -> TurnOutcome:
        writer = spec.participant(req.participant_id)
        ctx = TurnContext(
            run_id=record.run_id, spec=spec, participant=writer, ledger=record.state,
            spans=spans, store=self._store, policy=ReportWriterPolicy(*sections),
            tools=self._tools, on_token=section_tokens([s.section_id for s in sections], on_token),
        )  # fmt: skip
        return await self._executor.execute(req, ctx)

    # Committing

    async def _commit(
        self,
        record: _Record,
        rev: _Revision,
        outcomes: Sequence[TurnOutcome],
        events: Sequence[tuple[str, dict[str, Any]]],
        on_event: EventCallback | None,
    ) -> Report:
        """One transaction: the writer turns (if any), the revision and its events."""
        draft = Report(
            report_id="", run_id=record.run_id, template_id=rev.template.template_id,
            revision=0, status=rev.status, sections=rev.sections, structured=rev.structured,
            protected_fields=rev.protected, edited_by=rev.edited_by, created_at=now_iso(),
            error=rev.error,
        )  # fmt: skip
        body = render_report_markdown(draft, rev.template, record.spec, record.metrics)
        saved = {
            "template": rev.template.model_dump(mode="json"),
            "sections": [s.model_dump(mode="json") for s in rev.sections],
            "error": rev.error,
        }
        stored: list[EventRow] = []
        async with self._store.tx() as tx:
            for outcome in outcomes:
                await self._commit_turn(tx, record.run_id, outcome)
            state_id = await self._store.artifacts.put(
                tx, json.dumps(saved, sort_keys=True).encode("utf-8"), "application/json"
            )
            row = await self._store.reports.insert_revision(
                tx, run_id=record.run_id, template_id=rev.template.template_id,
                status=rev.status, body=body + _STATE_MARK.format(state_id) + "\n",
                structured=rev.structured, protected_fields=rev.protected,
                edited_by=rev.edited_by,
            )  # fmt: skip
            for kind, data in events:
                payload = data | {"report_id": row.report_id, "revision": row.revision}
                stored.append(await self._store.events.append(tx, record.run_id, kind, payload))
        for ev in stored:
            if on_event is not None:
                on_event(ev)
        return _report(row, rev.sections, body).model_copy(update={"error": rev.error})

    async def _commit_turn(self, tx: Tx, run_id: str, o: TurnOutcome) -> None:
        prompt = await self._store.artifacts.put(tx, o.prompt, "application/json")
        transcript = await self._store.artifacts.put(tx, o.transcript, "application/json")
        stamp = now_iso()
        await self._store.turns.upsert(
            tx,
            TurnRow(
                run_id=run_id, turn_id=o.turn_id, step_index=None,
                participant_id=o.participant_id, kind=o.kind.value, phase=o.phase,
                round=o.round, status=o.status, attempts=o.attempts,
                request_hash=o.request_hash, prompt_artifact=prompt,
                transcript_artifact=transcript, output=o.output,
                violations=o.violations or None, model_requested=o.model_requested,
                model_served=o.model_served, usage=dict(o.usage), latency_ms=o.latency_ms,
                error=o.error, created_at=stamp, finished_at=stamp,
            ),
        )  # fmt: skip


def _with_writer(spec: RunSpec, writer: ParticipantSpec) -> RunSpec:
    """The run spec with the writer added, so views and validation know the speaker."""
    others = [p for p in spec.participants if p.participant_id != writer.participant_id]
    return spec.model_copy(update={"participants": [*others, writer]})


def _section_from(section: SectionSpec, outcome: TurnOutcome) -> ReportSection:
    sid, title, turn_id = section.section_id, section.title, outcome.turn_id
    note = next((e for e in outcome.events if sid in e.tags[1:]), None)
    if outcome.status == "accepted" and note is not None:
        return ReportSection(
            section_id=sid, title=title, turn_id=turn_id, body_md=note.text,
            citations=list(note.citations), status="done",
            verification=event_verification("evidence", note.citations),
        )  # fmt: skip
    reason = outcome.error or "; ".join(outcome.violations) or "the writer returned nothing"
    body = f"This section could not be written after {outcome.attempts} attempt(s): {reason}"
    return ReportSection(
        section_id=sid, title=title, turn_id=turn_id, status="failed", error=reason, body_md=body
    )


def _edited(section: ReportSection, body: str) -> ReportSection:
    """A human-written section. Its earlier citations no longer describe the text."""
    return section.model_copy(
        update={
            "body_md": body,
            "citations": [],
            "verification": "not_applicable",
            "status": "edited",
            "error": None,
        }  # fmt: skip
    )


def _section_event(template: ReportTemplate, s: ReportSection, index: int) -> dict[str, Any]:
    return {
        "template_id": template.template_id, "section_id": s.section_id, "index": index,
        "total": len(template.sections), "status": s.status, "verification": s.verification,
        "turn_id": s.turn_id,
    }  # fmt: skip


def _report(row: ReportRow, sections: list[ReportSection], body: str) -> Report:
    return Report(
        report_id=row.report_id, run_id=row.run_id, template_id=row.template_id,
        revision=row.revision, status=row.status,  # type: ignore[arg-type]
        sections=sections, structured=row.structured, protected_fields=row.protected_fields,
        body=body, edited_by=row.edited_by, created_at=row.created_at,
    )  # fmt: skip
