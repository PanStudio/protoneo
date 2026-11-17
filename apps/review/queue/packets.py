"""Review packets: one folder per paper under ``inputs/<program_id>/packets/``.

A packet folder holds ``<key>.pdf``, ``<key>_details.pdf`` and the venue's blank offline
form ``<key>_review.txt``; the folder name is the key. Only the paper itself becomes a
source, so the panel never reads the system's details sheet. A scan is idempotent by
``(program_id, packet_key)``, and a packet it cannot read is reported rather than dropped.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from apps.review.analysis import analysis_worker
from apps.review.intake.submissions import SubmissionStore, new_submission_id
from apps.review.linklings import Block, LinklingsError, parse
from apps.review.programs import Submission
from apps.review.programs.store import ProgramStore
from protoneo.sdk import IngestOptions, KernelContext, Tx, now_iso, vision_options

__all__ = [
    "Packet",
    "PacketStore",
    "ScanReport",
    "SkippedPacket",
    "ingest_packet_pdf",
    "natural_key",
    "packet_pdf",
    "packets_root",
    "scan_packets",
]

APP = "review"
_TRACK = re.compile(r"^(?:<<\s*)?track\s*:\s*(.+?)\s*(?:>>)?\s*$", re.I)


class SkippedPacket(BaseModel):
    packet_key: str
    reason: str


class ScanReport(BaseModel):
    packets_dir: str
    added: list[str] = []
    existing: list[str] = []
    skipped: list[SkippedPacket] = []


@dataclass(frozen=True)
class Packet:
    submission_id: str
    program_id: str
    packet_key: str
    track: str | None
    form_text: str
    created_at: str


def natural_key(key: str) -> list[int | str]:
    """Sorts ``pap9`` before ``pap10``."""
    return [int(s) if s.isdigit() else s for s in re.split(r"(\d+)", key)]


def packets_root(ctx: KernelContext, program_id: str) -> Path:
    return ctx.home / "inputs" / program_id / "packets"


def packet_pdf(ctx: KernelContext, packet: Packet) -> Path:
    return packets_root(ctx, packet.program_id) / packet.packet_key / f"{packet.packet_key}.pdf"


class PacketStore:
    """Rows of ``app_review_packets``. Construct per use; it holds only the context."""

    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._tables = ctx.store.app(APP)

    async def for_program(self, program_id: str) -> list[Packet]:
        rows = await self._tables.fetchall(
            "SELECT * FROM app_review_packets WHERE program_id = ?", (program_id,)
        )
        packets = [Packet(**{k: r[k] for k in r.keys()}) for r in rows]
        return sorted(packets, key=lambda p: natural_key(p.packet_key))

    async def get(self, submission_id: str) -> Packet | None:
        row = await self._tables.fetchone(
            "SELECT * FROM app_review_packets WHERE submission_id = ?", (submission_id,)
        )
        return None if row is None else Packet(**{k: row[k] for k in row.keys()})

    async def program_ids(self) -> list[str]:
        rows = await self._tables.fetchall(
            "SELECT DISTINCT program_id FROM app_review_packets ORDER BY program_id"
        )
        return [r["program_id"] for r in rows]

    async def repoint(self, submission_id: str, source_id: str) -> None:
        """Sources are keyed by content, so a replaced PDF is a new source. The submission
        follows it, and the old compliance result no longer applies."""
        async with self._ctx.store.tx() as tx:
            await self._tables.execute(
                tx,
                "UPDATE app_review_submissions SET source_ids = ?, compliance = NULL "
                "WHERE submission_id = ?",
                (json.dumps([source_id]), submission_id),
            )

    async def insert(self, tx: Tx, packet: Packet) -> None:
        await self._tables.execute(
            tx,
            "INSERT INTO app_review_packets (submission_id, program_id, packet_key, track, "
            "form_text, created_at) VALUES (?,?,?,?,?,?)",
            (packet.submission_id, packet.program_id, packet.packet_key, packet.track,
             packet.form_text, packet.created_at),
        )  # fmt: skip


def _block_of(blocks: list[Block], key: str) -> Block:
    return next((b for b in blocks if b.submission == key), blocks[0])


def _track_of(form_text: str, block: Block) -> str | None:
    """The ``Track:`` line of the review block, if the venue's form has one."""
    for line in form_text.splitlines()[block.start : block.stop]:
        found = _TRACK.match(line.strip())
        if found:
            return found.group(1)
    return None


async def ingest_packet_pdf(ctx: KernelContext, path: Path, title: str) -> str:
    """Parse the paper as an upload does: vision on, in the background. Returns the source."""
    options = IngestOptions(vlm=vision_options(ctx.lineup, ctx.llm))
    return (await ctx.sources.submit_file(path, options, title=title)).source_id


async def _import(ctx: KernelContext, program_id: str, folder: Path) -> str | None:
    """Add the packet in ``folder``. The reason when it cannot be read."""
    key = folder.name
    pdf, form = folder / f"{key}.pdf", folder / f"{key}_review.txt"
    missing = [p.name for p in (pdf, form) if not p.is_file()]
    if missing:
        return f"missing {', '.join(missing)}"
    form_text = form.read_text(encoding="utf-8", errors="replace")
    try:
        block = _block_of(parse(form_text), key)
    except LinklingsError as exc:
        return f"{form.name}: {exc}"
    source_id = await ingest_packet_pdf(ctx, pdf, key)
    stamp = now_iso()
    # The form's title wins over whatever heading the parser finds in the PDF.
    submission = Submission(
        submission_id=new_submission_id(), program_id=program_id, title=block.title or "",
        source_ids=[source_id], created_at=stamp,
    )  # fmt: skip
    packet = Packet(
        submission_id=submission.submission_id, program_id=program_id, packet_key=key,
        track=_track_of(form_text, block), form_text=form_text, created_at=stamp,
    )  # fmt: skip
    async with ctx.store.tx() as tx:
        await SubmissionStore(ctx).insert(tx, submission)
        await PacketStore(ctx).insert(tx, packet)
    await analysis_worker(ctx).ensure(source_id)
    return None


async def scan_packets(ctx: KernelContext, program_id: str) -> ScanReport:
    """Import every packet folder not yet known for ``program_id``."""
    await ProgramStore(ctx).get(program_id)
    root = packets_root(ctx, program_id)
    report = ScanReport(packets_dir=str(root))
    if not root.is_dir():
        return report
    known = {p.packet_key for p in await PacketStore(ctx).for_program(program_id)}
    folders = [f for f in root.iterdir() if f.is_dir() and not f.name.startswith(".")]
    for folder in sorted(folders, key=lambda f: natural_key(f.name)):
        if folder.name in known:
            report.existing.append(folder.name)
            continue
        reason = await _import(ctx, program_id, folder)
        if reason is None:
            report.added.append(folder.name)
        else:
            report.skipped.append(SkippedPacket(packet_key=folder.name, reason=reason))
    return report
