"""Plain row types for kernel tables, and their SQLite codec.

Rows mirror the §5.3 columns one to one. JSON columns hold Python values here
and canonical JSON in the database; ``None`` in a nullable JSON column is SQL
NULL. The store sits below the ledger and runtime layers, so these rows carry
no pydantic types; callers convert.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field, fields
from typing import Any, ClassVar

from protoneo.core.canonical import canonical_json
from protoneo.core.errors import NotFound
from protoneo.store.db import Tx

__all__ = [
    "ArtifactRow",
    "CacheRow",
    "EnsembleRow",
    "EventRow",
    "JobRow",
    "LedgerRow",
    "ReportRow",
    "Row",
    "RunRow",
    "SourceRow",
    "SpanHit",
    "SpanRow",
    "StepRow",
    "TurnRow",
    "columns",
    "filters",
    "from_db",
    "insert_sql",
    "to_db",
    "update_row",
]

class Row:
    """Base for row dataclasses. ``json_fields`` lists JSON-encoded columns."""

    table: ClassVar[str] = ""
    json_fields: ClassVar[frozenset[str]] = frozenset()


def columns(cls: type[Row]) -> list[str]:
    return [f.name for f in fields(cls)]  # type: ignore[arg-type]


def insert_sql(cls: type[Row], verb: str = "INSERT") -> str:
    cols = columns(cls)
    return (
        f"{verb} INTO {cls.table} ({', '.join(cols)}) "
        f"VALUES ({', '.join(':' + c for c in cols)})"
    )


def to_db(row: Row) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in columns(type(row)):
        value = getattr(row, name)
        if name in row.json_fields and value is not None:
            value = canonical_json(value)
        out[name] = value
    return out


def from_db[R: Row](cls: type[R], raw: sqlite3.Row) -> R:
    values: dict[str, Any] = {}
    keys = raw.keys()
    for name in columns(cls):
        if name not in keys:
            continue
        value = raw[name]
        if name in cls.json_fields and value is not None:
            value = json.loads(value)
        values[name] = value
    return cls(**values)


def filters(**values: str | None) -> tuple[str, list[Any]]:
    """A ``WHERE`` clause for the given non-``None`` equality filters."""
    given = {k: v for k, v in values.items() if v is not None}
    if not given:
        return "", []
    return " WHERE " + " AND ".join(f"{k} = ?" for k in given), list(given.values())


async def update_row(
    tx: Tx, table: str, sets: dict[str, Any], where: str, keys: list[Any]
) -> None:
    """UPDATE one row or raise ``NotFound``. Column names come from code, never from data."""
    assignments = ", ".join(f"{col} = ?" for col in sets)
    count = await tx.execute(
        f"UPDATE {table} SET {assignments} WHERE {where}", [*sets.values(), *keys]
    )
    if count == 0:
        raise NotFound(f"{table} row not found: {keys}")


@dataclass(kw_only=True)
class ArtifactRow(Row):
    table: ClassVar[str] = "artifacts"
    artifact_id: str
    mime: str
    size: int
    inline: bytes | None = None
    path: str | None = None
    created_at: str


@dataclass(kw_only=True)
class RunRow(Row):
    table: ClassVar[str] = "runs"
    json_fields: ClassVar[frozenset[str]] = frozenset({"spec", "usage"})
    run_id: str
    workspace_id: str = "ws_local"
    app: str
    spec: dict[str, Any]
    spec_hash: str
    status: str
    stop_reason: str | None = None
    error: str | None = None
    parent_run_id: str | None = None
    ensemble_id: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None


@dataclass(kw_only=True)
class StepRow(Row):
    table: ClassVar[str] = "steps"
    json_fields: ClassVar[frozenset[str]] = frozenset({"plan"})
    run_id: str
    step_index: int
    protocol_path: str
    as_of_seq: int
    plan: Any
    status: str
    created_at: str
    finished_at: str | None = None
    human_wait: str = "block"
    human_deadline: str | None = None


@dataclass(kw_only=True)
class TurnRow(Row):
    table: ClassVar[str] = "turns"
    json_fields: ClassVar[frozenset[str]] = frozenset({"output", "violations", "usage"})
    run_id: str
    turn_id: str
    step_index: int | None = None
    participant_id: str
    kind: str
    phase: str
    round: int
    status: str = "pending"
    attempts: int = 0
    request_hash: str | None = None
    prompt_artifact: str | None = None
    transcript_artifact: str | None = None
    output: Any = None
    violations: Any = None
    model_requested: str | None = None
    model_served: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    latency_ms: int | None = None
    error: str | None = None
    created_at: str
    finished_at: str | None = None


@dataclass(kw_only=True)
class LedgerRow(Row):
    """One ledger event. ``seq`` and ``event_id`` are assigned by ``LedgerGateway.append``."""

    table: ClassVar[str] = "ledger"
    json_fields: ClassVar[frozenset[str]] = frozenset(
        {"targets", "addressed_to", "value", "citations", "tags", "ext"}
    )
    run_id: str = ""
    seq: int = 0
    event_id: str = ""
    turn_id: str | None = None
    speaker: str
    kind: str
    criterion_id: str | None = None
    targets: list[str] = field(default_factory=list)
    addressed_to: list[str] = field(default_factory=list)
    text: str = ""
    value: Any = None
    confidence: float | None = None
    citations: list[dict[str, Any]] = field(default_factory=list)
    verification: str
    tags: list[str] = field(default_factory=list)
    ext: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""


@dataclass(kw_only=True)
class EventRow(Row):
    table: ClassVar[str] = "events"
    json_fields: ClassVar[frozenset[str]] = frozenset({"data"})
    run_id: str
    seq: int
    type: str
    data: dict[str, Any]
    created_at: str


@dataclass(kw_only=True)
class SourceRow(Row):
    table: ClassVar[str] = "sources"
    json_fields: ClassVar[frozenset[str]] = frozenset({"meta"})
    source_id: str
    workspace_id: str = "ws_local"
    kind: str
    title: str
    mime: str
    content_hash: str
    original_artifact: str | None = None
    markdown_artifact: str | None = None
    parser: str
    parser_version: str
    parse_options_hash: str
    status: str = "pending"
    error: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)
    created_at: str


@dataclass(kw_only=True)
class SpanRow(Row):
    """A span. ``locator`` is opaque text to the store (callers usually put JSON in it)."""

    table: ClassVar[str] = "spans"
    source_id: str
    span_id: str
    seq: int
    kind: str
    locator: str
    text: str


@dataclass(frozen=True)
class SpanHit:
    """A search result. ``score`` is the negated bm25 rank, so higher is better."""

    span: SpanRow
    score: float


@dataclass(kw_only=True)
class ReportRow(Row):
    """One report revision. ``body`` is text owned by the caller (for example JSON sections)."""

    table: ClassVar[str] = "reports"
    json_fields: ClassVar[frozenset[str]] = frozenset({"structured", "protected_fields"})
    report_id: str
    run_id: str
    template_id: str
    revision: int
    status: str
    body: str
    structured: dict[str, Any]
    protected_fields: list[str] = field(default_factory=list)
    edited_by: str | None = None
    created_at: str


@dataclass(kw_only=True)
class EnsembleRow(Row):
    table: ClassVar[str] = "ensembles"
    json_fields: ClassVar[frozenset[str]] = frozenset({"spec", "result"})
    ensemble_id: str
    spec: dict[str, Any]
    status: str
    result: Any = None
    created_at: str
    finished_at: str | None = None


@dataclass(kw_only=True)
class JobRow(Row):
    table: ClassVar[str] = "jobs"
    job_id: str
    kind: str
    ref_id: str
    status: str
    lease_owner: str | None = None
    lease_until: str | None = None
    attempts: int = 0
    error: str | None = None
    created_at: str
    updated_at: str


@dataclass(kw_only=True)
class CacheRow(Row):
    table: ClassVar[str] = "llm_cache"
    json_fields: ClassVar[frozenset[str]] = frozenset({"request", "response"})
    cache_key: str
    model: str
    request: Any
    response: Any
    created_at: str
