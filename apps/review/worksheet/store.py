"""``app_review_worksheets``: one row per job, holding the human's part of its form.

The ``fields`` column keeps the field states, the reviewer's crux rulings, the
verify-yourself items they checked, their approval, the digest of the last export and,
for a job without a packet, the offline file the reviewer gave once.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from apps.review.orchestrate import APP
from apps.review.worksheet.model import Approval, FieldState, Ruling, StoredWorksheet
from apps.review.worksheet.signoff import export_current, export_digest, signed_as_it_stands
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
             "form_text": sheet.form_text, "packet_key": sheet.packet_key,
             "rulings": {k: v.model_dump(mode="json") for k, v in sheet.rulings.items()},
             "checked": sheet.checked, "exported_digest": sheet.exported_digest,
             "approval": sheet.approval.model_dump(mode="json") if sheet.approval else None},
            sort_keys=True,
        )  # fmt: skip
        await self._tables.execute(
            tx,
            "INSERT OR REPLACE INTO app_review_worksheets "
            "(job_id, status, fields, exported_at, updated_at) VALUES (?,?,?,?,?)",
            (job_id, sheet.status, fields, sheet.exported_at, now_iso()),
        )

    async def finished(self, job_ids: Sequence[str]) -> set[str]:
        """The jobs whose reviewer is through: the venue's form exported or, with no form
        to export, the review signed as it stands. One query for a whole list."""
        if not job_ids:
            return set()
        marks = ", ".join("?" for _ in job_ids)
        rows = await self._tables.fetchall(
            "SELECT w.job_id, w.status, w.fields, w.exported_at, p.packet_key AS packet "
            "FROM app_review_worksheets w JOIN app_review_jobs j ON j.job_id = w.job_id "
            "LEFT JOIN app_review_packets p ON p.submission_id = j.submission_id "
            f"WHERE w.job_id IN ({marks})",
            list(job_ids),
        )
        done: set[str] = set()
        for row in rows:
            sheet = _sheet(row)
            if export_current(sheet):
                done.add(row["job_id"])
                continue
            if sheet.approval is None or row["packet"] or sheet.packet_key:
                continue
            if signed_as_it_stands(sheet.approval, sheet.states, sheet.rulings, sheet.checked):
                done.add(row["job_id"])
        return done

    async def packet_keys(self, submission_ids: Sequence[str]) -> dict[str, str]:
        """``submission_id -> packet_key`` for those of ``submission_ids`` with a packet."""
        unique = list(dict.fromkeys(submission_ids))
        if not unique:
            return {}
        marks = ", ".join("?" for _ in unique)
        rows = await self._tables.fetchall(
            "SELECT submission_id, packet_key FROM app_review_packets "
            f"WHERE submission_id IN ({marks})",
            unique,
        )
        return {str(r["submission_id"]): str(r["packet_key"]) for r in rows}

    async def packet(self, submission_id: str) -> tuple[str, str] | None:
        """``(packet_key, form_text)`` of the submission's packet, when it has one."""
        row = await self._tables.fetchone(
            "SELECT packet_key, form_text FROM app_review_packets WHERE submission_id = ?",
            (submission_id,),
        )
        return None if row is None else (row["packet_key"], row["form_text"])


def _sheet(row: Any) -> StoredWorksheet:
    data: dict[str, Any] = json.loads(row["fields"])
    sheet = StoredWorksheet(
        status=row["status"], exported_at=row["exported_at"],
        states={k: FieldState.model_validate(v) for k, v in data["states"].items()},
        form_text=data.get("form_text"), packet_key=data.get("packet_key"),
        rulings={k: Ruling.model_validate(v) for k, v in data.get("rulings", {}).items()},
        checked=dict(data.get("checked", {})),
        approval=Approval.model_validate(data["approval"]) if data.get("approval") else None,
        exported_digest=data.get("exported_digest"),
    )  # fmt: skip
    if sheet.exported_digest is None and sheet.exported_at and sheet.status == "exported":
        # Exported before exports kept a digest: what stands now is taken as what was
        # written, as before. The next save keeps it, so a later change shows.
        sheet.exported_digest = export_digest(sheet.states, sheet.rulings)
    return sheet
