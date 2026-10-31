"""Report templates of the review app, by template id."""

from __future__ import annotations

from collections.abc import Callable

from apps.review.programs import Program
from apps.review.reports.author_report import AUTHOR_REPORT, author_report_template
from apps.review.reports.reviewer_report import REVIEWER_REPORT, reviewer_report_template
from protoneo.sdk import Lineup, ReportTemplate

__all__ = ["TEMPLATES", "template_for"]

TEMPLATES: dict[str, Callable[[Program, Lineup], ReportTemplate]] = {
    AUTHOR_REPORT: author_report_template,
    REVIEWER_REPORT: reviewer_report_template,
}


def template_for(template_id: str, program: Program, lineup: Lineup) -> ReportTemplate:
    return TEMPLATES[template_id](program, lineup)
