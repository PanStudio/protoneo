"""Report templates of the review app, by template id."""

from __future__ import annotations

from collections.abc import Callable

from apps.review.programs import Program
from apps.review.reports.author_report import AUTHOR_REPORT, author_report_template
from apps.review.reports.reviewer_report import REVIEWER_REPORT, reviewer_report_template
from protoneo.sdk import Lineup, ReportTemplate

__all__ = ["TEMPLATES", "reports_for_role", "template_for"]

TEMPLATES: dict[str, Callable[[Program, Lineup], ReportTemplate]] = {
    AUTHOR_REPORT: author_report_template,
    REVIEWER_REPORT: reviewer_report_template,
}


ROLE_REPORT = {"reviewer": REVIEWER_REPORT}
"""The report each job role reads. Every other role reads the author report."""


def reports_for_role(program: Program, role: str) -> list[str]:
    """The one report a job in ``role`` builds: the role's own report when the program
    lists it, else the program's first. Building every listed report doubles the writer
    time, and a job reads one; another listed report is built on request."""
    listed = [t for t in program.reports if t in TEMPLATES]
    wanted = ROLE_REPORT.get(role, AUTHOR_REPORT)
    return [wanted] if wanted in listed else listed[:1]


def template_for(template_id: str, program: Program, lineup: Lineup) -> ReportTemplate:
    return TEMPLATES[template_id](program, lineup)
