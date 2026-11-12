"""Rows of ``app_review_analysis``, and the programs a source was submitted under."""

from __future__ import annotations

import json

from apps.review.analysis.contracts import ORDER, STAGES
from apps.review.analysis.models import AnalysisStage, PaperAnalysis
from protoneo.sdk import KernelContext, Tx, now_iso

__all__ = ["AnalysisStore", "empty_analysis", "pending_stages"]

APP = "review"


def pending_stages() -> list[AnalysisStage]:
    return [AnalysisStage(id=s, label=STAGES[s].label, status="pending") for s in ORDER]


def empty_analysis(source_id: str) -> PaperAnalysis:
    """The answer for a source that has no analysis row."""
    return PaperAnalysis(
        source_id=source_id, status="none", version=0, model=None, stages=pending_stages(),
        nodes=[], edges=[], usage={}, error=None, created_at=None, finished_at=None,
    )  # fmt: skip


class AnalysisStore:
    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._tables = ctx.store.app(APP)

    async def get(self, source_id: str) -> PaperAnalysis | None:
        row = await self._tables.fetchone(
            "SELECT body FROM app_review_analysis WHERE source_id = ?", (source_id,)
        )
        return None if row is None else PaperAnalysis.model_validate_json(row["body"])

    async def save(self, analysis: PaperAnalysis) -> None:
        now = now_iso()
        async with self._ctx.store.tx() as tx:
            await self._tables.execute(
                tx,
                "INSERT OR REPLACE INTO app_review_analysis "
                "(source_id, status, body, created_at, updated_at) VALUES (?,?,?,?,?)",
                (analysis.source_id, analysis.status, analysis.model_dump_json(),
                 analysis.created_at or now, now),
            )  # fmt: skip

    async def unfinished(self) -> list[str]:
        rows = await self._tables.fetchall(
            "SELECT source_id FROM app_review_analysis WHERE status IN ('waiting','running') "
            "ORDER BY created_at"
        )
        return [r["source_id"] for r in rows]

    async def cache_aids(
        self, tx: Tx, analysis: PaperAnalysis, key: str, artifact: str
    ) -> None:
        """A concurrent rebuild invalidates this pointer; never overwrite its analysis."""
        await self._tables.execute(
            tx,
            "UPDATE app_review_analysis SET body = json_set(body, '$.aids_cache', json(?)) "
            "WHERE source_id = ? AND status = 'done' AND json_extract(body, '$.version') = ? "
            "AND json_extract(body, '$.finished_at') IS ?",
            (json.dumps({"key": key, "artifact": artifact}), analysis.source_id,
             analysis.version, analysis.finished_at),
        )

    async def programs_of(self, source_id: str) -> list[str]:
        """The programs of every submission holding ``source_id``, in any position."""
        rows = await self._tables.fetchall(
            "SELECT program_id, source_ids FROM app_review_submissions WHERE source_ids LIKE ?",
            (f"%{source_id}%",),
        )
        return [r["program_id"] for r in rows if source_id in json.loads(r["source_ids"])]
