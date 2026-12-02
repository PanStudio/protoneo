"""All Write SQL stays inside its app namespace."""

from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any

from apps.write.models import (
    Session,
    SessionSummary,
    Turn,
    TurnBrief,
    Verdict,
    Verification,
    WriteEvent,
    WriteStatus,
)
from apps.write.preflight import AgentSelection
from protoneo.sdk import Conflict, KernelContext, NotFound, now_iso

LIVE = ("pending", "running")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:24]}"


class WriteStore:
    def __init__(self, ctx: KernelContext) -> None:
        self.ctx = ctx
        self.tables = ctx.store.app("write")

    async def create_session(
        self, workspace_path: str, active_file: str, origin_review_run_id: str | None
    ) -> Session:
        now = now_iso()
        session = Session(
            session_id=new_id("ws"), workspace_path=workspace_path, active_file=active_file,
            origin_review_run_id=origin_review_run_id, created_at=now, updated_at=now,
        )
        async with self.ctx.store.tx() as tx:
            await self.tables.execute(
                tx, "INSERT INTO app_write_sessions VALUES (?,?,?,?,?,?,?)",
                (session.session_id, session.workspace_path, session.active_file,
                 session.origin_review_run_id, None, now, now),
            )
        return session

    async def session(self, session_id: str) -> Session:
        row = await self.tables.fetchone(
            "SELECT * FROM app_write_sessions WHERE session_id = ?", (session_id,)
        )
        if row is None:
            raise NotFound(f"no write session {session_id!r}")
        return Session.model_validate(dict(row))

    async def sessions(self, limit: int = 100) -> list[Session]:
        rows = await self.tables.fetchall(
            "SELECT * FROM app_write_sessions ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        return [Session.model_validate(dict(row)) for row in rows]

    async def summaries(self, limit: int = 100) -> list[SessionSummary]:
        """The newest sessions with where their turns stand, in two reads."""
        sessions = await self.sessions(limit)
        rows = await self.tables.fetchall(
            "SELECT turn_id,session_id,status,changed_files,verdict,error,created_at,completed_at "
            "FROM app_write_turns WHERE session_id IN (SELECT session_id FROM "
            "app_write_sessions ORDER BY created_at DESC LIMIT ?) ORDER BY created_at, turn_id",
            (limit,),
        )
        briefs: dict[str, list[TurnBrief]] = {}
        for row in rows:
            briefs.setdefault(row["session_id"], []).append(TurnBrief(
                turn_id=row["turn_id"], status=row["status"],
                changed=len(json.loads(row["changed_files"])), verdict=row["verdict"],
                error=row["error"], created_at=row["created_at"],
                completed_at=row["completed_at"],
            ))
        out = []
        for session in sessions:
            turns = briefs.get(session.session_id, [])
            edits = [t for t in turns if t.status not in LIVE and t.changed]
            out.append(SessionSummary(
                **session.model_dump(), turns=len(turns), edits=len(edits),
                waiting=sum(1 for t in edits if t.verdict is None),
                latest=turns[-1] if turns else None,
                active=next((t for t in reversed(turns) if t.status in LIVE), None),
            ))
        return out

    async def set_agent_session(self, session_id: str, agent_id: str) -> None:
        async with self.ctx.store.tx() as tx:
            await self.tables.execute(
                tx, "UPDATE app_write_sessions SET agent_session_id = ?, updated_at = ? "
                "WHERE session_id = ?", (agent_id, now_iso(), session_id),
            )

    async def set_origin_review(self, session_id: str, run_id: str) -> None:
        async with self.ctx.store.tx() as tx:
            updated = await self.tables.execute(
                tx, "UPDATE app_write_sessions SET origin_review_run_id=?, updated_at=? "
                "WHERE session_id=? AND origin_review_run_id IS NULL",
                (run_id, now_iso(), session_id),
            )
        if not updated and (await self.session(session_id)).origin_review_run_id != run_id:
            raise Conflict("this session belongs to a different Review run")

    async def create_turn(
        self, session_id: str, task_prompt: str, weakness_ids: list[str],
        selection: AgentSelection, expected_file_sha256: str | None,
    ) -> Turn:
        turn = Turn(
            turn_id=new_id("wt"), session_id=session_id, task_prompt=task_prompt,
            weakness_ids=weakness_ids, status="pending", created_at=now_iso(),
            agent_target_id=selection.target_id, agent_model_id=selection.model_id,
            model_locality=selection.locality, writer=selection.writer,
            expected_file_sha256=expected_file_sha256,
        )
        try:
            async with self.ctx.store.tx() as tx:
                await self.tables.execute(
                    tx, "INSERT INTO app_write_turns "
                    "(turn_id,session_id,task_prompt,weakness_ids,status,created_at,"
                    "agent_target_id,agent_model_id,model_locality,writer,expected_file_sha256) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (turn.turn_id, session_id, task_prompt, json.dumps(weakness_ids),
                     "pending", turn.created_at, selection.target_id,
                     selection.model_id, selection.locality, selection.writer,
                     expected_file_sha256),
                )
        except sqlite3.IntegrityError as exc:
            raise Conflict("a Write turn is already active in this session") from exc
        return turn

    async def turn(self, turn_id: str) -> Turn:
        row = await self.tables.fetchone(
            "SELECT * FROM app_write_turns WHERE turn_id = ?", (turn_id,)
        )
        if row is None:
            raise NotFound(f"no write turn {turn_id!r}")
        data = dict(row)
        data["weakness_ids"] = json.loads(data["weakness_ids"])
        data["changed_files"] = json.loads(data["changed_files"])
        return Turn.model_validate(data)

    async def turns(self, session_id: str) -> list[Turn]:
        await self.session(session_id)
        rows = await self.tables.fetchall(
            "SELECT turn_id FROM app_write_turns WHERE session_id = ? "
            "ORDER BY created_at DESC", (session_id,)
        )
        return [await self.turn(row["turn_id"]) for row in rows]

    async def update_turn(
        self, turn_id: str, status: WriteStatus, *, exit_code: int | None = None,
        outcome: str | None = None, agent_session_id: str | None = None,
        diff_text: str = "", changed_files: list[str] | None = None,
        error: str | None = None,
    ) -> bool:
        completed = now_iso() if status in ("completed", "failed", "cancelled") else None
        async with self.ctx.store.tx() as tx:
            changed = await self.tables.execute(
                tx, "UPDATE app_write_turns SET status=?,exit_code=?,outcome=?,"
                "agent_session_id=?,diff_text=?,changed_files=?,error=?,completed_at=? "
                "WHERE turn_id=? AND status IN ('pending','running')",
                (status, exit_code, outcome, agent_session_id, diff_text,
                 json.dumps(changed_files or []), error, completed, turn_id),
            )
        return changed == 1

    async def set_verdict(self, turn_id: str, verdict: Verdict | None) -> Turn:
        """Keep or set aside the edit a settled turn proposed; ``None`` takes it back."""
        turn = await self.turn(turn_id)
        if turn.status in LIVE:
            raise Conflict("the writer is still on this turn")
        if not turn.changed_files:
            raise Conflict("this turn changed no file, so there is no edit to keep or set aside")
        async with self.ctx.store.tx() as tx:
            await self.tables.execute(
                tx, "UPDATE app_write_turns SET verdict=?, verdict_at=? WHERE turn_id=?",
                (verdict, now_iso() if verdict else None, turn_id),
            )
        return await self.turn(turn_id)

    async def event(self, turn_id: str, body: dict[str, Any]) -> None:
        async with self.ctx.store.tx() as tx:
            await self.tables.execute(
                tx, "INSERT INTO app_write_events (turn_id,body,created_at) VALUES (?,?,?)",
                (turn_id, json.dumps(body, ensure_ascii=False), now_iso()),
            )

    async def set_process_pid(self, turn_id: str, pid: int) -> bool:
        async with self.ctx.store.tx() as tx:
            changed = await self.tables.execute(
                tx, "UPDATE app_write_turns SET process_pid=? WHERE turn_id=? "
                "AND status IN ('pending','running')", (pid, turn_id),
            )
        return changed == 1

    async def events(self, turn_id: str, after: int = 0) -> list[WriteEvent]:
        rows = await self.tables.fetchall(
            "SELECT * FROM app_write_events WHERE turn_id=? AND event_id>? "
            "ORDER BY event_id LIMIT 200", (turn_id, after),
        )
        return [WriteEvent(
            event_id=row["event_id"], turn_id=row["turn_id"],
            body=json.loads(row["body"]), created_at=row["created_at"],
        ) for row in rows]

    async def recover(self) -> list[tuple[str, str]]:
        """Each unfinished turn and its workspace, which together name its processes' marker."""
        rows = await self.tables.fetchall(
            "SELECT t.turn_id,s.workspace_path FROM app_write_turns t "
            "JOIN app_write_sessions s ON s.session_id=t.session_id "
            "WHERE t.status IN ('pending','running')"
        )
        return [(str(row["turn_id"]), str(row["workspace_path"])) for row in rows]

    async def fail_interrupted(self, turn_id: str) -> bool:
        async with self.ctx.store.tx() as tx:
            changed = await self.tables.execute(
                tx, "UPDATE app_write_turns SET status='failed',outcome='interrupted',"
                "error='server restarted during this turn',completed_at=? "
                "WHERE turn_id=? AND status IN ('pending','running')",
                (now_iso(), turn_id),
            )
            if changed:
                await self.tables.execute(
                    tx, "INSERT INTO app_write_events (turn_id,body,created_at) VALUES (?,?,?)",
                    (turn_id, json.dumps({
                        "type": "write_status", "status": "failed", "outcome": "interrupted",
                    }), now_iso()),
                )
        return changed == 1

    async def add_verification(
        self, session_id: str, turn_id: str, source_id: str,
        review_job_id: str, review_run_id: str,
    ) -> Verification:
        record = Verification(
            verification_id=new_id("wv"), session_id=session_id, turn_id=turn_id,
            source_id=source_id, review_job_id=review_job_id,
            review_run_id=review_run_id, created_at=now_iso(),
        )
        async with self.ctx.store.tx() as tx:
            await self.tables.execute(
                tx, "INSERT INTO app_write_verifications VALUES (?,?,?,?,?,?,?)",
                (record.verification_id, record.session_id, record.turn_id,
                 record.source_id, record.review_job_id, record.review_run_id,
                 record.created_at),
            )
        return record

    async def verifications(self, session_id: str) -> list[Verification]:
        await self.session(session_id)
        rows = await self.tables.fetchall(
            "SELECT * FROM app_write_verifications WHERE session_id=? "
            "ORDER BY created_at DESC", (session_id,),
        )
        return [Verification.model_validate(dict(row)) for row in rows]
