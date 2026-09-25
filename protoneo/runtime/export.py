"""Run exporters: the kernel JSON record plus formats apps add (architecture §15.3, §16).

An ``Exporter`` turns one run (and optionally one report revision) into bytes
with a file name and a MIME type. The kernel ships ``RecordExporter``, format
``json``: the durable record with the spec, run row, turns, ledger, closing
decisions and metrics. Apps add formats through ``AppManifest.exporters``;
``exporters_for`` lists what a run's app offers, with the kernel's first.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any, Protocol

from protoneo.core.canonical import to_plain

if TYPE_CHECKING:
    from protoneo.runtime.context import KernelContext

__all__ = ["ExportResult", "Exporter", "RecordExporter", "exporters_for"]


@dataclass(frozen=True)
class ExportResult:
    filename: str
    mime: str
    content: bytes


class Exporter(Protocol):
    format: str
    mime: str

    async def export(
        self, ctx: KernelContext, run_id: str, *, report_id: str | None
    ) -> ExportResult: ...


class RecordExporter:
    """The run's durable record as one JSON document with sorted keys."""

    format = "json"
    mime = "application/json"

    async def export(
        self, ctx: KernelContext, run_id: str, *, report_id: str | None
    ) -> ExportResult:
        record = await ctx.runs.record(run_id)
        run = asdict(record.run)
        body: dict[str, Any] = {
            "run": {k: v for k, v in run.items() if k != "spec"},
            "spec": to_plain(record.spec),
            "turns": [asdict(t) for t in record.turns],
            "ledger": [to_plain(e) for e in record.ledger.events],
            "decisions": {k: to_plain(v) for k, v in record.decisions.items()},
            "metrics": record.metrics.model_dump(mode="json"),
        }
        if report_id is not None:
            report = await ctx.reports.get(report_id)
            body["report"] = report.model_dump(mode="json")
        text = json.dumps(body, indent=2, sort_keys=True, default=str) + "\n"
        return ExportResult(f"{run_id}.json", self.mime, text.encode("utf-8"))


def exporters_for(ctx: KernelContext, app: str) -> dict[str, Exporter]:
    """Export formats for a run of ``app``: the kernel JSON, then the app's own."""
    found: dict[str, Exporter] = {RecordExporter.format: RecordExporter()}
    manifest = ctx.apps.get(app)
    for make in manifest.exporters if manifest is not None else []:
        exporter = make(ctx)
        found.setdefault(exporter.format, exporter)
    return found
