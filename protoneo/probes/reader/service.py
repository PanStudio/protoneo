"""Reader: grounded conversations with one source (D-40).

A conversation belongs to a source and may be bound to a run whose record the
reader can cite read-only; the record is reloaded for every question, so a
live run's new events become citable. Model calls go through the context's
gateway, so the LLM cache captures them as it captures runs (``protoneo serve``
defaults to ``capture``). Their tags name the source, so
``protoneo cassette export --source SOURCE_ID`` carries them and
``replay_strict`` answers them offline.

``ask`` stores the question as an ``answering`` exchange and
answers it in a background task, so a client that disconnects does not stop
the answer: it is stored and can be fetched. A conversation answers one
question at a time. ``close`` interrupts unfinished answers and stores them
as ``interrupted``; an ``answering`` exchange that no live task owns and that
is older than the answer timeout is reported as ``interrupted`` when read.
"""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable, Sequence
from datetime import datetime, timedelta
from pathlib import Path

from protoneo.core.clock import now, now_iso
from protoneo.core.errors import (
    Conflict,
    GatewayUnavailable,
    NotFound,
    ProtoNeoError,
)
from protoneo.core.ids import new_id
from protoneo.core.reading import (
    READER_ROLE,
    Anchor,
    Conversation,
    ConversationDetail,
    ReaderAnswer,
    ReaderDone,
    ReaderError,
    ReaderEvent,
    ReaderExchange,
    ReaderStarted,
    ReaderStatus,
)
from protoneo.core.spec import Span
from protoneo.llm.active import ActiveLineup, as_active
from protoneo.llm.errors import sanitize_error_message
from protoneo.llm.gateway import LLMGateway
from protoneo.llm.lineup import Lineup, ModelBinding
from protoneo.probes.reader.answer import Outcome, answer_question
from protoneo.probes.reader.prompt import RULE_FILES, build_prompt, load_rules
from protoneo.probes.reader.record import load_record
from protoneo.sources.notes import check_anchor, check_run_reads
from protoneo.sources.service import SourceService
from protoneo.sources.verify import SpanLookup
from protoneo.store import ConversationRow, ExchangeRow, SourceRow, Store

__all__ = ["ANSWER_TIMEOUT_S", "Reader", "Session"]

log = logging.getLogger(__name__)

ANSWER_TIMEOUT_S = 600.0
_STALE = timedelta(seconds=ANSWER_TIMEOUT_S + 300)
_SPAN_CACHE = 4
_TITLE_CAP = 80
_TERMINAL = (ReaderDone, ReaderError)


class Session:
    """The events of one answer: ``started``, then what the task emits, to the end."""

    def __init__(self, exchange: ReaderExchange, queue: asyncio.Queue[ReaderEvent]) -> None:
        self.exchange = exchange
        self._queue = queue

    async def events(self) -> AsyncIterator[ReaderEvent]:
        yield ReaderStarted(exchange=self.exchange)
        while True:
            event = await self._queue.get()
            yield event
            if isinstance(event, _TERMINAL):
                return


def _conversation(row: ConversationRow) -> Conversation:
    return Conversation(
        conversation_id=row.conversation_id, source_id=row.source_id, run_id=row.run_id,
        title=row.title, exchange_count=row.exchange_count, created_at=row.created_at,
        updated_at=row.updated_at,
    )  # fmt: skip


def _exchange(row: ExchangeRow) -> ReaderExchange:
    return ReaderExchange.model_validate(
        {
            "exchange_id": row.exchange_id, "conversation_id": row.conversation_id,
            "seq": row.seq, "question": row.question, "anchor": row.anchor,
            "status": row.status, "answer": row.answer, "error": row.error, "model": row.model,
            "latency_ms": row.latency_ms, "prompt_tokens": row.prompt_tokens,
            "completion_tokens": row.completion_tokens, "created_at": row.created_at,
            "completed_at": row.completed_at,
        }
    )  # fmt: skip


class Reader:
    def __init__(
        self,
        store: Store,
        sources: SourceService,
        llm: LLMGateway,
        lineup: Lineup | ActiveLineup | None,
        *,
        timeout_s: float = ANSWER_TIMEOUT_S,
        rule_files: Sequence[Path] = RULE_FILES,
    ) -> None:
        self._store = store
        self._sources = sources
        self._llm = llm
        self._lineups = as_active(lineup)
        self._timeout = timeout_s
        self._rule_files = tuple(rule_files)
        self._busy: set[str] = set()
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._spans: OrderedDict[tuple[str, ...], list[Span]] = OrderedDict()
        self._closing = False

    def binding(self) -> ModelBinding:
        """The model the ``reader`` role runs on; 503 when the lineup binds none."""
        lineup = self._lineups.current
        if lineup is None:
            raise GatewayUnavailable("no lineup is loaded, so there is no reader model")
        try:
            return lineup.resolve(READER_ROLE)
        except NotFound as exc:
            raise GatewayUnavailable(str(exc)) from exc

    # Conversations

    async def conversations(
        self, source_id: str, limit: int, offset: int = 0
    ) -> tuple[list[Conversation], bool]:
        await self._sources.get(source_id)
        rows = await self._store.reading.conversations(source_id, limit + 1, offset)
        return [_conversation(r) for r in rows[:limit]], len(rows) > limit

    async def create(self, source_id: str, run_id: str | None, title: str | None) -> Conversation:
        await self._sources.get(source_id)
        if run_id is not None:
            await check_run_reads(self._store, run_id, source_id)
        stamp = now_iso()
        row = ConversationRow(
            conversation_id=new_id("cnv"), source_id=source_id, run_id=run_id,
            title=(title or "").strip(), created_at=stamp, updated_at=stamp,
        )  # fmt: skip
        async with self._store.tx() as tx:
            await self._store.reading.insert_conversation(tx, row)
        return _conversation(row)

    async def detail(self, conversation_id: str) -> ConversationDetail:
        conversation = await self._conversation(conversation_id)
        exchanges = await self._exchanges(conversation_id)
        return ConversationDetail(**conversation.model_dump(), exchanges=exchanges)

    async def latest(
        self, source_id: str, title: str, run_id: str | None
    ) -> ConversationDetail | None:
        await self._sources.get(source_id)
        row = await self._store.reading.latest_conversation(source_id, title, run_id)
        if row is None:
            return None
        exchanges = await self._exchanges(row.conversation_id)
        return ConversationDetail(**_conversation(row).model_dump(), exchanges=exchanges)

    async def delete(self, conversation_id: str) -> None:
        await self._conversation(conversation_id)
        if conversation_id in self._busy:
            raise Conflict("the conversation is answering a question; delete it afterwards")
        async with self._store.tx() as tx:
            await self._store.reading.delete_conversation(tx, conversation_id)

    async def exchange(self, conversation_id: str, exchange_id: str) -> ReaderExchange:
        row = await self._store.reading.exchange(exchange_id)
        if row is None or row.conversation_id != conversation_id:
            raise NotFound(f"no exchange {exchange_id!r} in conversation {conversation_id!r}")
        return (await self._swept([row]))[0]

    async def _conversation(self, conversation_id: str) -> Conversation:
        row = await self._store.reading.conversation(conversation_id)
        if row is None:
            raise NotFound(f"conversation {conversation_id!r} not found")
        return _conversation(row)

    async def _exchanges(self, conversation_id: str) -> list[ReaderExchange]:
        return await self._swept(await self._store.reading.exchanges(conversation_id))

    async def _swept(self, rows: list[ExchangeRow]) -> list[ReaderExchange]:
        """Exchanges, with orphaned ``answering`` ones stored as ``interrupted``."""
        out: list[ReaderExchange] = []
        for row in rows:
            if (
                row.status == "answering" and row.conversation_id not in self._busy
                and now() - datetime.fromisoformat(row.created_at) > _STALE
            ):  # fmt: skip
                detail = "the server stopped before the answer finished"
                row = await self._finish(row, "interrupted", error=detail)
            out.append(_exchange(row))
        return out

    # Asking

    async def ask(
        self, conversation_id: str, question: str, span_ids: Sequence[str], quote: str | None
    ) -> Session:
        """Store the question and start answering it; errors here precede the stream."""
        conversation = await self._conversation(conversation_id)
        binding = self.binding()
        if self._closing:
            raise GatewayUnavailable("the server is stopping")
        if conversation_id in self._busy:
            raise Conflict("the conversation is already answering a question")
        self._busy.add(conversation_id)
        try:
            spans = await self._ready_spans(conversation.source_id)
            anchor = check_anchor(spans, span_ids, quote)
            exchange = await self._insert(conversation, question.strip(), anchor)
            queue: asyncio.Queue[ReaderEvent] = asyncio.Queue()
            loop = asyncio.get_running_loop()

            def emit(event: ReaderEvent) -> None:
                loop.call_soon_threadsafe(queue.put_nowait, event)

            work = self._answer(conversation, exchange, spans, binding, emit)
            task = asyncio.create_task(work, name=f"reader-{exchange.exchange_id}")
        except BaseException:
            self._busy.discard(conversation_id)
            raise
        self._tasks[exchange.exchange_id] = task
        task.add_done_callback(lambda _: self._tasks.pop(exchange.exchange_id, None))
        return Session(exchange, queue)

    async def _ready_spans(self, source_id: str) -> list[Span]:
        row = await self._sources.get(source_id)
        if row.status != "ready":
            raise Conflict(f"source {source_id!r} is not ready (status {row.status})")
        return await self._cached_spans(row)

    async def _cached_spans(self, row: SourceRow) -> list[Span]:
        key = (row.source_id, row.content_hash, row.parser_version, row.parse_options_hash)
        if key in self._spans:
            self._spans.move_to_end(key)
            return self._spans[key]
        spans = await self._sources.spans(row.source_id)
        self._spans[key] = spans
        while len(self._spans) > _SPAN_CACHE:
            self._spans.popitem(last=False)
        return spans

    async def _insert(
        self, conversation: Conversation, question: str, anchor: Anchor
    ) -> ReaderExchange:
        row = ExchangeRow(
            exchange_id=new_id("xch"), conversation_id=conversation.conversation_id,
            question=question, anchor=anchor.model_dump(), status="answering",
            created_at=now_iso(),
        )  # fmt: skip
        async with self._store.tx() as tx:
            row = await self._store.reading.insert_exchange(tx, row)
            if not conversation.title:
                title = " ".join(question.split())
                if len(title) > _TITLE_CAP:
                    title = title[: _TITLE_CAP - 1] + "…"
                await self._store.reading.name_conversation(tx, conversation.conversation_id, title)
        return _exchange(row)

    async def _answer(
        self,
        conversation: Conversation,
        exchange: ReaderExchange,
        spans: list[Span],
        binding: ModelBinding,
        emit: Callable[[ReaderEvent], None],
    ) -> None:
        xid = exchange.exchange_id
        started = now()
        stored: ReaderExchange | None = None
        detail = ""
        # Whatever happens, even a store that cannot record the failure, the
        # conversation is freed and the stream gets its final event.
        try:
            try:
                async with asyncio.timeout(self._timeout):
                    outcome = await self._compose(conversation, exchange, spans, binding, emit)
                stored = await self._complete(exchange, outcome, started)
            except TimeoutError:
                detail = f"the reader took longer than {self._timeout:.0f} s"
            except ProtoNeoError as exc:
                detail = sanitize_error_message(exc)
            except asyncio.CancelledError:
                detail = "the server stopped before the answer finished"
                await self._fail(exchange, "interrupted", detail, started)
                raise
            except Exception as exc:
                log.exception("reader exchange %s failed", xid)
                detail = sanitize_error_message(f"{type(exc).__name__}: {exc}")
            if stored is None:
                await self._fail(exchange, "failed", detail, started)
        finally:
            self._busy.discard(conversation.conversation_id)
            done = ReaderDone(exchange=stored) if stored else None
            emit(done or ReaderError(exchange_id=xid, detail=detail or "the answer failed"))

    async def _compose(
        self,
        conversation: Conversation,
        exchange: ReaderExchange,
        spans: list[Span],
        binding: ModelBinding,
        emit: Callable[[ReaderEvent], None],
    ) -> Outcome:
        xid = exchange.exchange_id
        emit(ReaderStatus(exchange_id=xid, phase="reading"))
        history = [x for x in await self._exchanges(conversation.conversation_id)
                   if x.seq < exchange.seq]  # fmt: skip
        record = None
        if conversation.run_id is not None:
            record = await load_record(self._store, conversation.run_id, spans)
        prompt = build_prompt(
            rules=load_rules(self._rule_files), spans=spans, question=exchange.question,
            anchor=exchange.anchor, history=history, record=record, binding=binding,
            model_info=self._llm.capabilities(binding.route),
        )  # fmt: skip
        emit(ReaderStatus(exchange_id=xid, phase="reading", detail=prompt.source_coverage))
        tags = {
            "kind": "reader", "conversation_id": conversation.conversation_id,
            "exchange_id": xid, "source_id": conversation.source_id,
        }  # fmt: skip
        return await answer_question(
            llm=self._llm, binding=binding, prompt=prompt, lookup=SpanLookup(spans),
            exchange_id=xid, tags=tags, emit=emit,
        )  # fmt: skip

    async def _complete(
        self, exchange: ReaderExchange, outcome: Outcome, started: datetime
    ) -> ReaderExchange:
        row = self._row(exchange, "complete", started, outcome.answer)
        row.model = outcome.model
        row.prompt_tokens, row.completion_tokens = outcome.prompt_tokens, outcome.completion_tokens
        return _exchange(await self._finish(row, "complete"))

    async def _fail(
        self, exchange: ReaderExchange, status: str, detail: str, started: datetime
    ) -> None:
        """Store a failure; a store that fails too is logged, and the row reads as
        ``interrupted`` once stale."""
        row = self._row(exchange, status, started, None)
        try:
            await self._finish(row, status, error=detail)
        except Exception:
            log.exception("could not store the %s reader exchange %s", status, row.exchange_id)

    def _row(
        self, exchange: ReaderExchange, status: str, started: datetime, answer: ReaderAnswer | None
    ) -> ExchangeRow:
        return ExchangeRow(
            exchange_id=exchange.exchange_id, conversation_id=exchange.conversation_id,
            seq=exchange.seq, question=exchange.question, anchor=exchange.anchor.model_dump(),
            status=status, answer=answer.model_dump(mode="json") if answer else None,
            latency_ms=int((now() - started).total_seconds() * 1000),
            created_at=exchange.created_at,
        )  # fmt: skip

    async def _finish(self, row: ExchangeRow, status: str, error: str | None = None) -> ExchangeRow:
        """Store the outcome if the exchange is still answering; the stored row either way."""
        row.status, row.error, row.completed_at = status, error, now_iso()
        async with self._store.tx() as tx:
            await self._store.reading.finish_exchange(tx, row)
        stored = await self._store.reading.exchange(row.exchange_id)
        return stored if stored is not None else row

    async def close(self) -> None:
        """Interrupt unfinished answers; each stores itself as ``interrupted``."""
        self._closing = True
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
