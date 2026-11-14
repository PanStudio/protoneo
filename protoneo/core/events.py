"""Durable runtime event type names (architecture §12.3).

These are the ``type`` values of rows in the ``events`` table. Token deltas are
ephemeral and never use these names.
"""

from __future__ import annotations

from typing import Final, Literal, get_args

__all__ = [
    "DURABLE_EVENT_TYPES",
    "HUMAN_TURN_AWAITING",
    "INTERVENTION",
    "LEDGER_APPENDED",
    "REPORT_COMPLETED",
    "REPORT_SECTION_DONE",
    "RUN_CANCELLED",
    "RUN_COMPLETED",
    "RUN_CREATED",
    "RUN_FAILED",
    "RUN_PAUSED",
    "RUN_RESUMED",
    "RUN_STARTED",
    "RUN_STOPPED",
    "SOURCE_FAILED",
    "SOURCE_READY",
    "STEP_COMPLETED",
    "STEP_STARTED",
    "TURN_ACCEPTED",
    "TURN_FAILED",
    "TURN_RETRY",
    "TURN_STARTED",
    "TURN_WAITING",
    "EventType",
]

EventType = Literal[
    "run_created",
    "run_started",
    "step_started",
    "turn_started",
    "turn_retry",
    "turn_waiting",
    "turn_accepted",
    "turn_failed",
    "ledger_appended",
    "human_turn_awaiting",
    "intervention",
    "step_completed",
    "run_paused",
    "run_resumed",
    "run_stopped",
    "run_completed",
    "run_failed",
    "run_cancelled",
    "report_section_done",
    "report_completed",
    "source_ready",
    "source_failed",
]

RUN_CREATED: Final = "run_created"
RUN_STARTED: Final = "run_started"
STEP_STARTED: Final = "step_started"
TURN_STARTED: Final = "turn_started"
TURN_RETRY: Final = "turn_retry"
TURN_WAITING: Final = "turn_waiting"
"""A turn's model call is held by the node gate (D-43) until its node can load the model."""
TURN_ACCEPTED: Final = "turn_accepted"
TURN_FAILED: Final = "turn_failed"
LEDGER_APPENDED: Final = "ledger_appended"
HUMAN_TURN_AWAITING: Final = "human_turn_awaiting"
INTERVENTION: Final = "intervention"
STEP_COMPLETED: Final = "step_completed"
RUN_PAUSED: Final = "run_paused"
RUN_RESUMED: Final = "run_resumed"
RUN_STOPPED: Final = "run_stopped"
RUN_COMPLETED: Final = "run_completed"
RUN_FAILED: Final = "run_failed"
RUN_CANCELLED: Final = "run_cancelled"
REPORT_SECTION_DONE: Final = "report_section_done"
REPORT_COMPLETED: Final = "report_completed"
SOURCE_READY: Final = "source_ready"
SOURCE_FAILED: Final = "source_failed"

DURABLE_EVENT_TYPES: Final[frozenset[str]] = frozenset(get_args(EventType))
