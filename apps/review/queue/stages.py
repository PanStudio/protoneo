"""The stage of a paper in the program queue, a pure function of its records (D-36).

A stage is never stored. ``PaperFacts`` holds what the records say about one paper and
everything here reads only that, so a restart or a late event cannot leave a row in a
state its records do not support.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

__all__ = [
    "ActionKind",
    "FailureKind",
    "NextAction",
    "PaperFacts",
    "ReportStatus",
    "Stage",
    "failure_of",
    "needs_you",
    "next_action",
    "stage_of",
]

Stage = Literal[
    "preparing", "ready", "queued", "panel", "agenda", "debate", "drafting",
    "your_review", "exported", "failed",
]  # fmt: skip
ActionKind = Literal["start", "open_agenda", "open_review", "download", "open_paper", "retry"]
ReportStatus = Literal["none", "building", "done", "failed"]
FailureKind = Literal["source", "analysis", "run", "report"]

_NEEDS_YOU: frozenset[Stage] = frozenset({"agenda", "your_review"})


@dataclass(frozen=True)
class PaperFacts:
    """What the records say about one paper. Run fields are empty until a job exists."""

    source_status: str
    source_error: str | None = None
    analysis_status: str = "none"
    analysis_error: str | None = None
    compliance_done: bool = False
    job_id: str | None = None
    run_status: str | None = None
    run_error: str | None = None
    stop_reason: str | None = None
    gate_open: bool = False
    gate_answered: bool = False
    report_status: ReportStatus = "none"
    report_error: str | None = None
    worksheet_status: str | None = None


@dataclass(frozen=True)
class NextAction:
    kind: ActionKind
    label: str
    href: str | None


def failure_of(f: PaperFacts) -> tuple[FailureKind, str] | None:
    """Why the paper cannot move, or None. A retry acts on the kind."""
    if f.job_id is None:
        if f.source_status == "failed":
            return "source", f.source_error or "the source failed to parse"
        if f.source_status == "ready" and f.analysis_status == "failed":
            return "analysis", f.analysis_error or "the analysis failed"
        return None
    if f.worksheet_status == "exported":
        return None
    if f.run_status in (None, "failed", "cancelled"):
        return "run", f.run_error or f.stop_reason or "the run did not finish"
    if f.run_status == "completed" and f.report_status == "failed":
        return "report", f.report_error or "the report failed"
    return None


def _before_job(f: PaperFacts) -> Stage:
    if f.source_status != "ready" or f.analysis_status != "done" or not f.compliance_done:
        return "preparing"
    return "ready"


def _running(f: PaperFacts) -> Stage:
    return "debate" if f.gate_answered else "panel"


def stage_of(f: PaperFacts) -> Stage:
    if failure_of(f) is not None:
        return "failed"
    if f.job_id is None:
        return _before_job(f)
    if f.worksheet_status == "exported":
        return "exported"
    if f.run_status == "created":
        return "queued"
    if f.run_status == "completed":
        return "drafting" if f.report_status != "done" else "your_review"
    # Recovery resubmits a held run, so it shows ``running`` for a moment; the open turn decides.
    if f.gate_open:
        return "agenda"
    return _running(f)


def needs_you(stage: Stage) -> bool:
    return stage in _NEEDS_YOU


def next_action(stage: Stage, facts: PaperFacts, submission_id: str) -> NextAction:
    paper = f"/review/submissions/{submission_id}"
    job = f"/review/jobs/{facts.job_id}"
    match stage:
        case "ready":
            return NextAction("start", "Start panel", None)
        case "agenda":
            return NextAction("open_agenda", "Open agenda", f"{job}?tab=agenda")
        case "your_review":
            return NextAction("open_review", "Open review", f"{job}?tab=review")
        case "exported":
            return NextAction("download", "Download", f"{job}?tab=review")
        case "failed":
            return NextAction("retry", "Retry", None)
        case "panel" | "debate" | "drafting":
            return NextAction("open_paper", "Open paper", job)
    return NextAction("open_paper", "Open paper", paper)
