"""Interview probe: ask one participant why, at any point in the record (§10.1).

``InterviewProbe.interview`` runs one ``interview`` turn outside the protocol
(phase ``probe``, no step index). The participant sees the ledger as it stood
at ``as_of_seq`` (default: the end of the run), through the visibility it had
in its last scheduled turn at that point, plus the question itself. Later
events never enter the prompt. A blind view hides the question event, so the
question text is also written into the turn instructions.

The probe writes the question; the model never does. It is spoken by the
asker (``probe:user`` by default), a human participant that exists only for
this turn: it is recorded on the question event and in the turn events, never
added to the run spec, so the panel's view labels stay what they were in the
deliberation. An accepted turn commits the turn row, its artifacts, the
question and the answer events in one transaction (I-4), and emits
``turn_accepted`` and ``ledger_appended``. A failed turn commits its turn row
and ``turn_failed`` only, so no unanswered question is left open.

Interview turns may emit only ``answer`` and ``note`` (§8.6), so they cannot
change stances or decisions. Every answer must cite source spans or ledger
events, and span quotes must verify (the probe runs with ``strict``
citations). Answers target only the question: other events the model points
at become event citations, so an interview never closes a deliberation item.
Probe turns and their events are left out of every interview view, so each
interview sees the record and not earlier interviews.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict

from protoneo.core.canonical import sha256_hex
from protoneo.core.clock import now, now_iso
from protoneo.core.errors import Conflict, ContractViolation, NotFound, ValidationFailed
from protoneo.core.events import LEDGER_APPENDED, TURN_ACCEPTED, TURN_FAILED
from protoneo.core.spec import Citation, ParticipantSpec, RunSpec, Span
from protoneo.core.turns import AgendaItem, TurnKind, TurnRequest, Visibility, make_turn_id
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent, LedgerEventDraft, Verification
from protoneo.ledger.views import SYSTEM_SPEAKER, LedgerView
from protoneo.llm.gateway import LLMGateway
from protoneo.participants.executor import TurnContext, TurnExecutor
from protoneo.participants.outcome import TurnOutcome
from protoneo.policy.base import OutputContract, Policy, RenderedPrompt
from protoneo.runtime.events import EventService, EventTx
from protoneo.sources.render import group_by_source, span_marker
from protoneo.sources.verify import SpanLookup, event_verification, verify_citations
from protoneo.store import LedgerRow, Store, TurnRow
from protoneo.tools.registry import ToolRegistry

__all__ = [
    "DEFAULT_ASKER",
    "PROBE_PHASE",
    "InterviewAnswer",
    "InterviewPolicy",
    "InterviewProbe",
    "asker_participant",
    "interview_turn_id",
]

PROBE_PHASE = "probe"
DEFAULT_ASKER = "probe:user"
INTERVIEW_STEP_BASE = 20_000
"""Interview turn IDs use a step index no protocol reaches, and a kind no protocol uses."""
DEFAULT_VISIBILITY: Visibility = "anonymized"

SpansFor = Callable[[list[str]], Awaitable[list[Span]]]
TokenCallback = Callable[[str], None]


def asker_participant(asker: str) -> ParticipantSpec:
    """The on-demand human participant who asks. It is never added to the run spec."""
    return ParticipantSpec(
        participant_id=asker, kind="human", role="interviewer", capabilities=set()
    )


def interview_turn_id(
    run_id: str, participant_id: str, question_seq: int, asker: str, question: str, as_of: int
) -> str:
    """A turn ID distinct per question. Protocol IDs never use the ``interview:`` kind."""
    digest = sha256_hex(f"{asker}\n{as_of}\n{question}")[:12]
    kind = f"interview:{question_seq}:{digest}"
    return make_turn_id(run_id, INTERVIEW_STEP_BASE, participant_id, kind)


class InterviewAnswer(BaseModel):
    """The result of one interview. ``events`` are the committed answer and note events."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    turn_id: str
    participant_id: str
    asker: str
    question: str
    as_of_seq: int
    status: Literal["accepted", "failed"]
    question_event_id: str | None = None
    answer_event_ids: list[str] = []
    text: str = ""
    """The answer events' text, joined by blank lines."""
    citations: list[Citation] = []
    """Every citation of the answer events, with its kernel-computed status."""
    verification: Verification | None = None
    events: list[LedgerEvent] = []
    model_requested: str
    model_served: str | None = None
    attempts: int = 0
    latency_ms: int = 0
    violations: list[str] = []
    error: str | None = None


class InterviewPolicy(Policy):
    """Wraps the run's policy for one interview turn.

    Contract, prompt and system rules come from the run's policy. After it
    interprets the output, answers are pointed at the question alone and must
    carry at least one citation; the kernel checks of §8.6 still run after this.
    """

    name = "interview"
    version = "1"
    strictness: ClassVar[Literal["strict", "flag"]] = "strict"

    def __init__(self, inner: Policy, question_event_id: str) -> None:
        self.inner = inner
        self.question_event_id = question_event_id

    def system_rules(self, participant: ParticipantSpec, spec: RunSpec) -> str:
        return self.inner.system_rules(participant, spec)

    def contract(
        self, req: TurnRequest, participant: ParticipantSpec, spec: RunSpec
    ) -> OutputContract:
        return self.inner.contract(req, participant, spec)

    def render(self, req: TurnRequest, view: LedgerView, spec: RunSpec) -> RenderedPrompt | None:
        return self.inner.render(req, view, spec)

    def interpret(
        self, req: TurnRequest, output: dict[str, Any], view: LedgerView, spec: RunSpec
    ) -> list[LedgerEventDraft]:
        drafts = [self._retarget(d) for d in self.inner.interpret(req, output, view, spec)]
        problems = [
            f"{d.local_id} (answer): cite at least one source span or ledger event"
            for d in drafts
            if d.kind == "answer" and not d.citations
        ]
        if not any(d.kind == "answer" for d in drafts):
            problems.append(
                f"reply with at least one answer event to the question {self.question_event_id}"
            )
        if problems:
            raise ContractViolation(problems)
        return drafts

    def _retarget(self, d: LedgerEventDraft) -> LedgerEventDraft:
        if d.kind != "answer":
            return d
        cited = {c.event_id for c in d.citations}
        extra = [
            Citation(event_id=t)
            for t in d.targets
            if t != self.question_event_id and t not in cited and t.startswith("e")
        ]
        return d.model_copy(update={"targets": [], "citations": [*d.citations, *extra]})


def _instructions(question: str, question_id: str, as_of: int, asker_label: str | None) -> str:
    who = f", shown as {asker_label}," if asker_label else ""
    return (
        f"A person outside the panel{who} asks you a question (event {question_id}):\n"
        f'"{question.strip()}"\n\n'
        f"Answer as the participant you were in this deliberation, from the record as it "
        f"stood at event e{as_of}. Emit at least one answer event. Support every point with "
        f"citations: quote source spans word for word, or cite ledger event IDs. This turn "
        f"cannot change any stance or decision."
    )


class InterviewProbe:
    """Interviews participants of stored runs. Construct once and reuse."""

    def __init__(
        self,
        store: Store,
        llm: LLMGateway,
        tools: ToolRegistry,
        policies: Mapping[str, Policy],
        spans_for: SpansFor,
        *,
        events: EventService | None = None,
    ) -> None:
        self._store = store
        self._tools = tools
        self._policies = policies
        self._spans_for = spans_for
        self._events = events if events is not None else EventService(store)
        self._executor = TurnExecutor(llm)

    async def interview(
        self,
        run_id: str,
        participant_id: str,
        question: str,
        *,
        as_of_seq: int | None = None,
        asker: str = DEFAULT_ASKER,
        about: str | None = None,
        passages: Sequence[Citation] = (),
        visibility: Visibility | None = None,
        on_token: TokenCallback | None = None,
    ) -> InterviewAnswer:
        """Ask ``participant_id`` ``question`` about the record as of ``as_of_seq``.

        ``about`` names the ledger event the question is about; the question
        event targets it. ``passages`` are source quotes the question is about;
        they are verified and stay on the question event. ``visibility`` overrides
        the view the participant had in its last scheduled turn at ``as_of_seq``.
        Raises ``NotFound`` for an unknown run or participant and
        ``ValidationFailed`` for a bad question, asker, seq or event.
        """
        spec, participant, policy = await self._load(run_id, participant_id)
        _check_request(spec, participant, question, asker)
        prefix, tip, as_of = await self._record(run_id, as_of_seq, about)
        q_seq = tip + 1
        turn_id = interview_turn_id(run_id, participant_id, q_seq, asker, question, as_of)
        spans = await self._spans_for(list(spec.sources))
        checked = verify_citations(passages, SpanLookup(spans))
        q_event = _question(
            run_id, turn_id, q_seq, participant_id, question, asker, about, as_of, checked
        )
        judges = [p.participant_id for p in spec.participants if "adjudicate" in p.capabilities]
        state = reduce([*prefix, q_event], adjudicators=judges)
        if visibility is None:
            visibility = await self._visibility(run_id, participant_id, as_of)
        label = None
        if visibility != "blind":
            view = LedgerView.build(
                state, viewer_id=participant_id, visibility=visibility,
                participants=spec.participants, seed=spec.seed,
            )  # fmt: skip
            label = view.label_for(asker)
        req = TurnRequest(
            turn_id=turn_id, participant_id=participant_id, kind=TurnKind.INTERVIEW,
            phase=PROBE_PHASE, round=0, visibility=visibility, as_of_seq=q_seq,
            agenda=[AgendaItem(kind="event", ref=q_event.event_id)] if label else [],
            instructions=_instructions(question, q_event.event_id, as_of, label)
            + _passage_lines(checked, spans),
            protocol_path=PROBE_PHASE,
        )  # fmt: skip
        ctx = TurnContext(
            run_id=run_id, spec=spec, participant=participant, ledger=state,
            spans=spans, store=self._store,
            policy=InterviewPolicy(policy, q_event.event_id), tools=self._tools,
            on_token=on_token,
        )  # fmt: skip
        outcome = await self._executor.execute(req, ctx)
        stored = await self._commit(run_id, q_event, outcome, as_of, asker)
        return _answer(run_id, q_event, outcome, as_of, asker, stored)

    async def check(
        self,
        run_id: str,
        participant_id: str,
        question: str,
        *,
        as_of_seq: int | None = None,
        asker: str = DEFAULT_ASKER,
        about: str | None = None,
    ) -> None:
        """Raise what :meth:`interview` would for a bad request, without asking anyone.

        Also raises ``Conflict`` for a question already asked at this point of the
        record, which :meth:`interview` finds only after the model has answered.
        """
        spec, participant, _ = await self._load(run_id, participant_id)
        _check_request(spec, participant, question, asker)
        _, tip, as_of = await self._record(run_id, as_of_seq, about)
        turn_id = interview_turn_id(run_id, participant_id, tip + 1, asker, question, as_of)
        if await self._store.turns.get(run_id, turn_id) is not None:
            raise Conflict(
                "this question was already asked at this point of the record; "
                "ask it in other words to ask again"
            )

    async def _load(
        self, run_id: str, participant_id: str
    ) -> tuple[RunSpec, ParticipantSpec, Policy]:
        run = await self._store.runs.get(run_id)
        if run is None:
            raise NotFound(f"run {run_id!r} not found")
        spec = RunSpec.model_validate(run.spec)
        policy = self._policies.get(spec.policy)
        if policy is None:
            raise ValidationFailed(f"no policy {spec.policy!r} is registered")
        return spec, spec.participant(participant_id), policy

    async def _record(
        self, run_id: str, as_of_seq: int | None, about: str | None
    ) -> tuple[list[LedgerEvent], int, int]:
        """The record's events up to the as-of seq, the ledger tip and the as-of seq.

        Probe turns and their events are not part of the record."""
        probe_turns = {
            t.turn_id for t in await self._store.turns.list_for_run(run_id)
            if t.phase == PROBE_PHASE
        }  # fmt: skip
        rows = await self._store.ledger.read(run_id)
        record = [_event(r) for r in rows if r.turn_id not in probe_turns]
        tip = rows[-1].seq if rows else 0
        as_of = _as_of(as_of_seq, record, tip)
        prefix = [e for e in record if e.seq <= as_of]
        if about is not None and about not in {e.event_id for e in prefix}:
            raise ValidationFailed(f"event {about!r} is not in the record at seq {as_of}")
        return prefix, tip, as_of

    async def _visibility(self, run_id: str, participant_id: str, as_of: int) -> Visibility:
        """The visibility of the participant's last scheduled turn at ``as_of``."""
        found: Visibility = DEFAULT_VISIBILITY
        for step in await self._store.steps.list_for_run(run_id):
            if step.as_of_seq > as_of:
                break
            for plan in step.plan:
                if plan.get("participant_id") == participant_id and plan.get("visibility"):
                    found = plan["visibility"]
        return found

    async def _commit(
        self, run_id: str, q_event: LedgerEvent, outcome: TurnOutcome, as_of: int, asker: str
    ) -> list[LedgerRow]:
        """Turn row, artifacts, question and answer events in one transaction (I-4)."""
        async with self._events.tx() as etx:
            tx = etx.tx
            if await self._store.turns.get_in_tx(tx, run_id, outcome.turn_id) is not None:
                raise Conflict(f"interview turn {outcome.turn_id!r} is already recorded")
            prompt = await self._store.artifacts.put(tx, outcome.prompt, "application/json")
            transcript = await self._store.artifacts.put(tx, outcome.transcript, "application/json")
            await self._store.turns.upsert(tx, _turn_row(run_id, outcome, prompt, transcript))
            stored: list[LedgerRow] = []
            if outcome.status == "accepted":
                start = await self._store.ledger.max_seq_in_tx(tx, run_id) + 1
                rows = _ledger_rows(run_id, q_event, outcome, start)
                stored = await self._store.ledger.append(tx, run_id, rows)
            await _emit(etx, run_id, outcome, q_event, as_of, asker, stored)
        return stored


def _check_request(spec: RunSpec, participant: ParticipantSpec, question: str, asker: str) -> None:
    problems: list[str] = []
    if participant.kind != "ai":
        problems.append(f"participant {participant.participant_id!r} is not an AI participant")
    if not question.strip():
        problems.append("the question is empty")
    if not asker.strip() or asker == SYSTEM_SPEAKER:
        problems.append(f"asker {asker!r} is not allowed")
    elif any(p.participant_id == asker and p.kind == "ai" for p in spec.participants):
        problems.append(f"asker {asker!r} is an AI participant of the run")
    if problems:
        raise ValidationFailed(errors=problems)


def _as_of(requested: int | None, record: Sequence[LedgerEvent], tip: int) -> int:
    end = record[-1].seq if record else 0
    if requested is None:
        return end
    if requested < 0 or requested > tip:
        raise ValidationFailed(f"as_of_seq {requested} is outside the ledger (0 to {tip})")
    return min(requested, end)


def _event(row: LedgerRow) -> LedgerEvent:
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


def _question(
    run_id: str,
    turn_id: str,
    seq: int,
    participant_id: str,
    question: str,
    asker: str,
    about: str | None,
    as_of: int,
    citations: Sequence[Citation] = (),
) -> LedgerEvent:
    """The question the probe writes, at its provisional ``seq``."""
    return LedgerEvent(
        local_id=f"e{seq}", kind="question", targets=[about] if about else [],
        addressed_to=[participant_id], text=question.strip(),
        ext={"probe": {"asker": asker, "as_of_seq": as_of}}, citations=list(citations),
        run_id=run_id, seq=seq, event_id=f"e{seq}", turn_id=turn_id, speaker=asker,
        verification=event_verification("question", citations) if citations else "not_applicable",
        created_at=now(),
    )  # fmt: skip


def _passage_lines(citations: Sequence[Citation], spans: Sequence[Span]) -> str:
    """The cited passages for the task, each with the marker the source shows it under."""
    if not citations:
        return ""
    groups = group_by_source(spans)
    markers = {
        s.span_id: span_marker(s.seq, k + 1 if len(groups) > 1 else None)
        for k, group in enumerate(groups)
        for s in group
    }
    lines = [f'{markers.get(c.span_id or "", c.span_id)} "{c.quote}"' for c in citations]
    return "\n\nThe question is about this passage of the source:\n" + "\n".join(lines)


def _ledger_rows(
    run_id: str, q_event: LedgerEvent, outcome: TurnOutcome, start: int
) -> list[LedgerRow]:
    """The question at ``start``, then the turn's events. The provisional question ID is
    remapped, since other writers may have appended since the turn was rendered."""
    q_id = f"e{start}"
    question = LedgerRow(
        run_id=run_id, turn_id=q_event.turn_id, speaker=q_event.speaker, kind="question",
        targets=list(q_event.targets), addressed_to=list(q_event.addressed_to),
        text=q_event.text, verification=q_event.verification, ext=dict(q_event.ext),
        citations=[c.model_dump(mode="json") for c in q_event.citations],
    )  # fmt: skip
    rows = outcome.to_ledger_rows(start + 1, run_id)
    old = q_event.event_id
    for row in rows:
        row.ext = {**row.ext, "probe": q_event.ext["probe"]}
        row.targets = [q_id if t == old else t for t in row.targets]
        if row.kind == "answer":
            row.targets = [q_id, *(t for t in row.targets if t != q_id)]
        for c in row.citations:
            if c.get("event_id") == old:
                c["event_id"] = q_id
    return [question, *rows]


def _turn_row(run_id: str, o: TurnOutcome, prompt: str, transcript: str) -> TurnRow:
    stamp = now_iso()
    return TurnRow(
        run_id=run_id, turn_id=o.turn_id, step_index=None, participant_id=o.participant_id,
        kind=o.kind.value, phase=o.phase, round=o.round, status=o.status,
        attempts=o.attempts, request_hash=o.request_hash, prompt_artifact=prompt,
        transcript_artifact=transcript, output=o.output, violations=list(o.violations),
        model_requested=o.model_requested, model_served=o.model_served, usage=dict(o.usage),
        latency_ms=o.latency_ms, error=o.error, created_at=stamp, finished_at=stamp,
    )  # fmt: skip


async def _emit(
    etx: EventTx,
    run_id: str,
    o: TurnOutcome,
    q_event: LedgerEvent,
    as_of: int,
    asker: str,
    stored: Sequence[LedgerRow],
) -> None:
    data = {
        "turn_id": o.turn_id, "participant_id": o.participant_id, "kind": o.kind.value,
        "phase": o.phase, "round": o.round, "step_index": None, "status": o.status,
        "attempts": o.attempts, "violations": list(o.violations), "error": o.error,
        "asker": asker_participant(asker).model_dump(mode="json"), "question": q_event.text,
        "about": q_event.targets[0] if q_event.targets else None, "as_of_seq": as_of,
        "question_event_id": stored[0].event_id if stored else None,
    }  # fmt: skip
    await etx.emit(run_id, TURN_ACCEPTED if o.status == "accepted" else TURN_FAILED, data)
    if stored:
        appended = {
            "turn_id": o.turn_id, "from_seq": stored[0].seq, "to_seq": stored[-1].seq,
            "event_ids": [r.event_id for r in stored],
        }  # fmt: skip
        await etx.emit(run_id, LEDGER_APPENDED, appended)


def _answer(
    run_id: str,
    q_event: LedgerEvent,
    o: TurnOutcome,
    as_of: int,
    asker: str,
    stored: Sequence[LedgerRow],
) -> InterviewAnswer:
    events = [_event(r) for r in stored[1:]]
    answers = [e for e in events if e.kind == "answer"]
    citations = [c for e in answers for c in e.citations]
    return InterviewAnswer(
        run_id=run_id, turn_id=o.turn_id, participant_id=o.participant_id, asker=asker,
        question=q_event.text, as_of_seq=as_of, status=o.status,
        question_event_id=stored[0].event_id if stored else None,
        answer_event_ids=[e.event_id for e in answers],
        text="\n\n".join(e.text for e in answers), citations=citations,
        verification=event_verification("answer", citations) if answers else None,
        events=events, model_requested=o.model_requested, model_served=o.model_served,
        attempts=o.attempts, latency_ms=o.latency_ms, violations=list(o.violations),
        error=o.error,
    )  # fmt: skip
