"""Batches: one program over many submissions, each run to its end, a few at a time.

A batch keeps one item per input. Launching an item runs its intake compliance checks
right after ingest and stores them with its submission. An item that fails to ingest,
launch or run keeps its error and the batch moves on. Running a batch again touches only
unfinished items: a run that a stopped process left behind continues from its last
committed turn (I-7), and an item that never launched starts over.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from apps.review.analysis import analysis_worker
from apps.review.intake.submissions import SubmissionStore
from apps.review.jobs import LaunchRequest, launch
from apps.review.orchestrate import resume_run
from apps.review.programs import JobRole, PolicyAck
from apps.review.programs.store import ProgramStore
from protoneo.sdk import (
    Conflict,
    IngestOptions,
    KernelContext,
    NotFound,
    ValidationFailed,
    now_iso,
    vision_options,
)

__all__ = [
    "DOCUMENT_SUFFIXES",
    "Batch",
    "BatchItem",
    "BatchStore",
    "Drive",
    "create_batch",
    "discover_inputs",
    "resume_and_report",
    "run_batch",
]

APP = "review"
TERMINAL = frozenset({"completed", "failed", "cancelled"})
DOCUMENT_SUFFIXES = frozenset({".pdf", ".md", ".markdown", ".tex", ".zip"})


@dataclass(frozen=True)
class Batch:
    batch_id: str
    program_id: str
    label: str
    role: JobRole
    seed: int
    policy_ack: PolicyAck | None
    created_at: str


@dataclass(frozen=True)
class BatchItem:
    batch_id: str
    item_key: str
    input_path: str
    job_id: str | None = None
    run_id: str | None = None
    status: str = "pending"
    error: str | None = None


def discover_inputs(paths: list[Path]) -> list[tuple[str, Path]]:
    """``(key, document)`` per submission, sorted by key.

    A file is one submission keyed by its stem. A directory of documents gives one
    submission per document. A directory of packet folders gives one per folder, keyed by
    the folder name, whose main document is the one named after the folder.
    """
    found: dict[str, Path] = {}
    for path in paths:
        for key, doc in _inputs_of(Path(path).expanduser().resolve()):
            if key in found:
                raise ValidationFailed(f"two inputs share the key {key!r}: {found[key]}, {doc}")
            found[key] = doc
    if not found:
        raise ValidationFailed(f"no documents found in {[str(p) for p in paths]}")
    return sorted(found.items())


def _docs(folder: Path) -> list[Path]:
    return sorted(
        f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in DOCUMENT_SUFFIXES
    )


def _inputs_of(path: Path) -> list[tuple[str, Path]]:
    if path.is_file():
        return [(path.stem, path)]
    if not path.is_dir():
        raise NotFound(f"no file or directory {path}")
    docs = _docs(path)
    packets = sorted(d for d in path.iterdir() if d.is_dir() and not d.name.startswith("."))
    if docs or not packets:
        return [(f.stem, f) for f in docs]
    return [(d.name, _packet_document(d)) for d in packets]


def _packet_document(folder: Path) -> Path:
    docs = _docs(folder)
    named = [f for f in docs if f.stem == folder.name]
    if len(named) == 1:
        return named[0]
    if len(docs) == 1:
        return docs[0]
    raise ValidationFailed(
        f"packet {folder} holds {len(docs)} documents and none is named {folder.name}.*"
    )


class BatchStore:
    """Batches in ``app_review_batches`` and their items in ``app_review_batch_items``."""

    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._tables = ctx.store.app(APP)

    async def insert(self, batch: Batch, items: list[BatchItem]) -> None:
        ack = None if batch.policy_ack is None else batch.policy_ack.model_dump_json()
        async with self._ctx.store.tx() as tx:
            await self._tables.execute(
                tx,
                "INSERT INTO app_review_batches (batch_id, program_id, label, role, seed, "
                "policy_ack, created_at) VALUES (?,?,?,?,?,?,?)",
                (batch.batch_id, batch.program_id, batch.label, batch.role, batch.seed, ack,
                 batch.created_at),
            )  # fmt: skip
            await self._tables.executemany(
                tx,
                "INSERT INTO app_review_batch_items (batch_id, item_key, input_path, status) "
                "VALUES (?,?,?,?)",
                [(i.batch_id, i.item_key, i.input_path, i.status) for i in items],
            )

    async def get(self, batch_id: str) -> Batch:
        row = await self._tables.fetchone(
            "SELECT * FROM app_review_batches WHERE batch_id = ?", (batch_id,)
        )
        if row is None:
            raise NotFound(f"no review batch {batch_id!r}")
        data: dict[str, Any] = dict(row)
        ack = data.pop("policy_ack")
        return Batch(**data, policy_ack=None if ack is None else PolicyAck.model_validate_json(ack))

    async def recent(self, limit: int = 50) -> list[Batch]:
        rows = await self._tables.fetchall(
            "SELECT batch_id FROM app_review_batches ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        return [await self.get(r["batch_id"]) for r in rows]

    async def items(self, batch_id: str) -> list[BatchItem]:
        rows = await self._tables.fetchall(
            "SELECT * FROM app_review_batch_items WHERE batch_id = ? ORDER BY item_key",
            (batch_id,),
        )
        return [BatchItem(**dict(r)) for r in rows]

    async def save(self, item: BatchItem) -> None:
        async with self._ctx.store.tx() as tx:
            await self._tables.execute(
                tx,
                "UPDATE app_review_batch_items SET job_id = ?, run_id = ?, status = ?, "
                "error = ? WHERE batch_id = ? AND item_key = ?",
                (item.job_id, item.run_id, item.status, item.error, item.batch_id,
                 item.item_key),
            )  # fmt: skip


async def create_batch(
    ctx: KernelContext,
    program_id: str,
    inputs: list[tuple[str, Path]],
    *,
    label: str = "",
    role: JobRole = "author",
    seed: int = 0,
    policy_ack: PolicyAck | None = None,
) -> Batch:
    program = await ProgramStore(ctx).get(program_id)
    if program.status != "confirmed":
        raise Conflict(f"program {program_id!r} is a draft; confirm it before launching")
    batch = Batch(
        batch_id=f"batch_{uuid.uuid4().hex[:20]}", program_id=program_id,
        label=label or program.name, role=role, seed=seed, policy_ack=policy_ack,
        created_at=now_iso(),
    )  # fmt: skip
    items = [BatchItem(batch.batch_id, key, str(path)) for key, path in inputs]
    await BatchStore(ctx).insert(batch, items)
    return batch


Drive = Callable[[KernelContext, str], Awaitable[tuple[str, str | None]]]
"""Runs one item's run until it stops; returns its status and stop reason."""


async def resume_and_report(ctx: KernelContext, run_id: str) -> tuple[str, str | None]:
    """The command line's drive: run to the end, then write the outputs and reports."""
    result = await resume_run(ctx, run_id)
    return result.status, result.summary.stop_reason


async def run_batch(
    ctx: KernelContext,
    batch_id: str,
    *,
    concurrency: int = 1,
    say: Callable[[str], None] = lambda _msg: None,
    drive: Drive = resume_and_report,
) -> list[BatchItem]:
    """Run every unfinished item of ``batch_id``; return all items when the batch stops.

    ``drive`` runs one launched item; the server passes one that leaves the reports to
    its report worker, so a report is never built twice."""
    store = BatchStore(ctx)
    batch = await store.get(batch_id)
    gate = asyncio.Semaphore(max(1, concurrency))
    pending = [i for i in await store.items(batch_id) if i.status != "completed"]

    async def one(item: BatchItem) -> None:
        async with gate:
            await _run_item(ctx, store, batch, item, say, drive)

    await asyncio.gather(*(one(i) for i in pending))
    return await store.items(batch_id)


async def _run_item(
    ctx: KernelContext, store: BatchStore, batch: Batch, item: BatchItem,
    say: Callable[[str], None], drive: Drive,
) -> None:  # fmt: skip
    try:
        if item.run_id is None:
            item = await _launch(ctx, store, batch, item, say)
        say(f"{item.item_key}: running {item.run_id}")
        status, stop_reason = await drive(ctx, item.run_id or "")
        done = status == "completed"
        state = "completed" if done else "failed" if status in TERMINAL else "stopped"
        item = replace(item, status=state, error=None if done else (stop_reason or status))
    except asyncio.CancelledError:
        await store.save(replace(item, status="stopped"))
        raise
    except Exception as exc:  # one bad submission must not stop the batch
        item = replace(item, status="failed", error=f"{type(exc).__name__}: {exc}")
    await store.save(item)
    say(f"{item.item_key}: {item.status}" + (f" ({item.error})" if item.error else ""))


async def _launch(
    ctx: KernelContext, store: BatchStore, batch: Batch, item: BatchItem,
    say: Callable[[str], None],
) -> BatchItem:  # fmt: skip
    path = Path(item.input_path)
    say(f"{item.item_key}: ingesting {path.name}")
    program = await ProgramStore(ctx).get(batch.program_id)
    confidential = program.confidentiality == "confidential"
    options = IngestOptions(vlm=vision_options(ctx.lineup, ctx.llm, confidential=confidential))
    source = await ctx.sources.ingest_file(path, options)
    if source.status != "ready":
        raise ValidationFailed(f"ingest of {path.name} failed: {source.error}")
    analysis = await analysis_worker(ctx).wait(source.source_id, program_id=batch.program_id)
    say(f"{item.item_key}: analysis {analysis.status}")
    req = LaunchRequest(
        source_ids=[source.source_id], program_id=batch.program_id, role=batch.role,
        seed=batch.seed, policy_ack=batch.policy_ack,
    )  # fmt: skip
    meta = {"input": path.name, "submission": item.item_key, "batch_id": batch.batch_id}
    job = await launch(ctx, req, start=False, extra_meta=meta)
    compliance = await SubmissionStore(ctx).compliance(job.submission_id)
    flags = compliance.flags if compliance else []
    say(f"{item.item_key}: compliance {' '.join(flags) or 'ok'}")
    item = replace(item, job_id=job.job_id, run_id=job.run_id, status="running", error=None)
    await store.save(item)
    return item
