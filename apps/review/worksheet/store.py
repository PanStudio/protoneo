"""``app_review_worksheets``: one row per job, holding the human's part of its form.

The ``fields`` column keeps the field states and, for a job without a packet, the offline
file the reviewer gave once.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from apps.review.orchestrate import APP
from apps.review.worksheet.model import FieldState, StoredWorksheet
from protoneo.sdk import KernelContext, now_iso


class WorksheetStore:
    def __init__(self, ctx: KernelContext) -> None:
        self._tables = ctx.store.app(APP)

    async def load(self, job_id: str, tx: Any = None) -> StoredWorksheet:
        row = await self._tables.fetchone(
            "SELECT status, fields, exported_at FROM app_review_worksheets WHERE job_id = ?",
            (job_id,), tx=tx,
        )  # fmt: skip
        return StoredWorksheet() if row is None else _sheet(row)

    async def load_many(self, job_ids: Sequence[str]) -> dict[str, StoredWorksheet]:
        """The stored worksheets among ``job_ids``; a job without one is left out."""
        unique = list(dict.fromkeys(job_ids))
        if not unique:
            return {}
        marks = ", ".join("?" for _ in unique)
        rows = await self._tables.fetchall(
            "SELECT job_id, status, fields, exported_at FROM app_review_worksheets "
            f"WHERE job_id IN ({marks})",
            unique,
        )
        return {str(r["job_id"]): _sheet(r) for r in rows}

    async def save(self, tx: Any, job_id: str, sheet: StoredWorksheet) -> None:
        fields = json.dumps(
            {"states": {k: v.model_dump(mode="json") for k, v in sheet.states.items()},
             "form_text": sheet.form_text, "packet_key": sheet.packet_key},
            sort_keys=True,
        )  # fmt: skip
        await self._tables.execute(
            tx,
            "INSERT OR REPLACE INTO app_review_worksheets "
            "(job_id, status, fields, exported_at, updated_at) VALUES (?,?,?,?,?)",
            (job_id, sheet.status, fields, sheet.exported_at, now_iso()),
        )

    async def packet(self, submission_id: str) -> tuple[str, str] | None:
        """``(packet_key, form_text)`` of the submission's packet, when it has one."""
        row = await self._tables.fetchone(
            "SELECT packet_key, form_text FROM app_review_packets WHERE submission_id = ?",
            (submission_id,),
        )
        return None if row is None else (row["packet_key"], row["form_text"])


def _sheet(row: Any) -> StoredWorksheet:
    data: dict[str, Any] = json.loads(row["fields"])
    return StoredWorksheet(
        status=row["status"], exported_at=row["exported_at"],
        states={k: FieldState.model_validate(v) for k, v in data["states"].items()},
        form_text=data.get("form_text"), packet_key=data.get("packet_key"),
    )  # fmt: skip
