"""Public, durable models for Write sessions and turns."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

WriteStatus = Literal["pending", "running", "completed", "failed", "cancelled"]
Verdict = Literal["kept", "set_aside"]


class Session(BaseModel):
    session_id: str
    workspace_path: str
    active_file: str
    origin_review_run_id: str | None = None
    agent_session_id: str | None = None
    created_at: str
    updated_at: str


class Turn(BaseModel):
    turn_id: str
    session_id: str
    task_prompt: str
    weakness_ids: list[str] = []
    agent_target_id: str = ""
    agent_model_id: str = ""
    model_locality: str = ""
    writer: str | None = None
    expected_file_sha256: str | None = None
    status: WriteStatus
    agent_session_id: str | None = None
    exit_code: int | None = None
    outcome: str | None = None
    diff_text: str = ""
    changed_files: list[str] = []
    error: str | None = None
    created_at: str
    completed_at: str | None = None
    verdict: Verdict | None = None
    verdict_at: str | None = None


class TurnBrief(BaseModel):
    """A turn as a session list shows it: no prompt, no diff."""

    turn_id: str
    status: WriteStatus
    changed: int
    verdict: Verdict | None = None
    error: str | None = None
    created_at: str
    completed_at: str | None = None


class SessionSummary(Session):
    """A session with where its turns stand, for the session list in one request."""

    turns: int
    edits: int
    waiting: int
    latest: TurnBrief | None = None
    active: TurnBrief | None = None


class SetVerdict(BaseModel):
    """Your word on a proposed edit; ``null`` takes it back."""

    verdict: Verdict | None


class WriteEvent(BaseModel):
    event_id: int
    turn_id: str
    body: dict[str, Any]
    created_at: str


class Verification(BaseModel):
    verification_id: str
    session_id: str
    turn_id: str
    source_id: str
    review_job_id: str
    review_run_id: str
    created_at: str


class CreateSession(BaseModel):
    workspace_path: str = Field(min_length=1)
    active_file: str = Field(min_length=1)
    origin_review_run_id: str | None = None


class CreateTurn(BaseModel):
    session_id: str
    task: str = Field(min_length=1, max_length=16000)
    # A workspace-editing PanCode agent, or "main" for PanCode's main agent;
    # omitted uses PanWrite's writer when installed, else the main agent.
    writer: str | None = Field(default=None, max_length=128)


class FromReview(BaseModel):
    session_id: str
    run_id: str
    weakness_ids: list[str] = Field(min_length=1, max_length=20)
    expected_file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    # A workspace-editing PanCode agent, or "main" for PanCode's main agent;
    # omitted uses PanWrite's writer when installed, else the main agent.
    writer: str | None = Field(default=None, max_length=128)


class DiffView(BaseModel):
    turn_id: str
    changed_files: list[str]
    diff_text: str


class StreamEnd(BaseModel):
    turn_id: str
    status: WriteStatus


class BrowseEntry(BaseModel):
    name: str
    path: str


class BrowseResult(BaseModel):
    path: str | None
    parent: str | None
    directories: list[BrowseEntry]
    files: list[BrowseEntry]


class VerifyRequest(BaseModel):
    program_id: Literal["self_check", "advisor_feedback"] = "self_check"


class WriterView(BaseModel):
    id: str
    name: str
    description: str


class Writers(BaseModel):
    writers: list[WriterView]
    default: str
