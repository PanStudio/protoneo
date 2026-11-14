"""The work behind ``protoneo run`` and ``protoneo openapi``.

``run_spec`` loads a spec file, ingests its sources, creates and starts the
run, prints each durable event as it commits, and prints a summary. It exits
0 only when the run completes. The spec file is a ``RunSpec`` plus two keys
the command consumes: ``source_files`` (paths relative to the spec file, used
unless ``--source`` is given) and ``participants[].lineup_role`` (a role of the
active lineup, resolved to its route and inference settings; ``--model``
overrides every AI participant's model instead).

``openapi_document`` builds the app on a throwaway context (temporary home,
``ScriptedLLM``, no lineup) so the document needs no network and no token.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any, TextIO

import yaml
from pydantic import ValidationError

from protoneo.api.v1.runs import check_run_spec
from protoneo.core.canonical import to_plain
from protoneo.core.errors import ProtoNeoError, ValidationFailed
from protoneo.core.events import TURN_STARTED
from protoneo.core.spec import RunSpec
from protoneo.llm.cache import import_cassette
from protoneo.llm.gateway import LLMGateway
from protoneo.llm.lineup import Lineup
from protoneo.runtime.context import KernelContext, build_context
from protoneo.sources.parsers import IngestOptions
from protoneo.sources.service import ParseFn
from protoneo.sources.vision import vision_options
from protoneo.store.paths import protoneo_home

__all__ = ["bind_models", "load_spec_file", "openapi_document", "run_spec"]

_DATA_WIDTH = 160


def load_spec_file(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValidationFailed(f"{path} does not hold a RunSpec mapping")
    return raw


def bind_models(raw: dict[str, Any], lineup: Lineup | None, model: str | None) -> None:
    """Replace each ``lineup_role`` with the role's route and inference, or ``model``."""
    for p in raw.get("participants") or []:
        role = p.pop("lineup_role", None)
        if p.get("kind") != "ai":
            continue
        if model is not None:
            p["model"] = model
        elif role is not None:
            if lineup is None:
                raise ValidationFailed(
                    f"participant {p.get('participant_id')!r} names lineup role {role!r} but "
                    "no lineup is active; set PROTONEO_LINEUP, pass --lineup, or pass --model"
                )
            binding = lineup.resolve(str(role))
            p["model"] = binding.route
            p.setdefault("inference", to_plain(binding.inference))


async def run_spec(
    args: argparse.Namespace,
    *,
    llm: LLMGateway | None = None,
    out: TextIO | None = None,
    parse_fn: ParseFn | None = None,
) -> int:
    """Run ``args.spec`` to its end. Tests pass a ScriptedLLM ``llm`` and a thread ``parse_fn``."""
    stream = out or sys.stdout
    replay: Path | None = getattr(args, "replay", None)
    try:
        ctx = await build_context(
            protoneo_home(), llm, lineup=args.lineup, parse_fn=parse_fn,
            llm_cache="replay_strict" if replay is not None else None,
        )  # fmt: skip
    except ProtoNeoError as exc:
        # A missing lineup or an unreachable gateway is a user error, not a traceback.
        return _report(exc, stream)
    try:
        if replay is not None:
            await import_cassette(ctx.store, replay)
        return await _drive(ctx, args, stream)
    except ProtoNeoError as exc:
        return _report(exc, stream)
    except ValidationError as exc:
        print(f"protoneo run: invalid spec: {exc}", file=stream)
        return 1
    finally:
        await ctx.close()


def _report(exc: ProtoNeoError, stream: TextIO) -> int:
    print(f"protoneo run: {exc.detail}", file=stream)
    for problem in getattr(exc, "errors", []):
        print(f"  - {problem}", file=stream)
    return 1


async def _ingest(ctx: KernelContext, files: list[Path], out: TextIO) -> list[str]:
    ids: list[str] = []
    for path in files:
        row = await ctx.sources.ingest_file(
            path, IngestOptions(vlm=vision_options(ctx.lineup, ctx.llm))
        )
        print(f"source {row.source_id} {row.status} {path.name}", file=out)
        if row.status != "ready":
            raise ValidationFailed(f"source {path} failed to parse: {row.error}")
        ids.append(row.source_id)
    return ids


async def _drive(ctx: KernelContext, args: argparse.Namespace, out: TextIO) -> int:
    spec_path = Path(args.spec)
    raw = load_spec_file(spec_path)
    listed = [spec_path.parent / str(p) for p in raw.pop("source_files", None) or []]
    files = [Path(p) for p in args.source] or listed
    bind_models(raw, ctx.lineup, args.model)
    raw["sources"] = [*(raw.get("sources") or []), *await _ingest(ctx, files, out)]
    spec = RunSpec.model_validate(raw)
    await check_run_spec(ctx, spec)
    run = await ctx.runs.create(spec, app=spec.app)
    print(f"run {run.run_id} created (app {spec.app}, policy {spec.policy})", file=out)
    started = time.monotonic()
    printer = asyncio.create_task(_print_events(ctx, run.run_id, out, args.follow))
    final = await ctx.runs.run_until_done(run.run_id)
    # The printer ends at the terminal event; a paused run has none.
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(asyncio.shield(printer), timeout=2.0)
    printer.cancel()
    await asyncio.gather(printer, return_exceptions=True)
    await _summary(ctx, run.run_id, time.monotonic() - started, out)
    return 0 if final.status == "completed" else 1


async def _print_events(ctx: KernelContext, run_id: str, out: TextIO, follow: bool) -> None:
    streams: list[asyncio.Task[None]] = []
    try:
        async for row in ctx.events.subscribe(run_id):
            data = json.dumps(row.data, sort_keys=True, default=str)
            if len(data) > _DATA_WIDTH:
                data = data[: _DATA_WIDTH - 3] + "..."
            print(f"{row.seq:>5} {row.type:<20} {data}", file=out, flush=True)
            if follow and row.type == TURN_STARTED:
                turn_id = str(row.data.get("turn_id", ""))
                streams.append(asyncio.create_task(_print_tokens(ctx, turn_id, out)))
    finally:
        for task in streams:
            task.cancel()
        await asyncio.gather(*streams, return_exceptions=True)


async def _print_tokens(ctx: KernelContext, turn_id: str, out: TextIO) -> None:
    async for text in ctx.tokens.subscribe(turn_id):
        print(f"      {turn_id} | {text.replace(chr(10), ' ')}", file=out, flush=True)


async def _summary(ctx: KernelContext, run_id: str, seconds: float, out: TextIO) -> None:
    record = await ctx.runs.record(run_id)
    turns = Counter(t.status for t in record.turns)
    models = sorted({t.model_served or t.model_requested or "?" for t in record.turns})
    usage = record.metrics.usage.total
    print(f"run {run_id}: {record.run.status} ({record.run.stop_reason})", file=out)
    print(f"  duration {seconds:.1f} s, turns {dict(sorted(turns.items()))}", file=out)
    print(f"  models {models}, tokens {usage.total_tokens}", file=out)
    for criterion_id, decision in record.decisions.items():
        print(f"  decision {criterion_id} = {decision.value} ({decision.text})", file=out)
    if record.run.error:
        print(f"  error {record.run.error}", file=out)


async def openapi_document() -> dict[str, Any]:
    """The server's OpenAPI document for the kernel and every discovered v2 app."""
    from protoneo.api.factory import create_app, split_manifests
    from protoneo.api.serve import discover_manifests
    from protoneo.llm.testing import ScriptedLLM

    os.environ.pop("PROTONEO_LINEUP", None)
    v2, _ = split_manifests(discover_manifests([]))
    with tempfile.TemporaryDirectory(prefix="protoneo-openapi-") as tmp:
        home = Path(tmp)
        ctx = await build_context(home, ScriptedLLM(), manifests=v2, db_path=home / "openapi.db")
        try:
            app = create_app(ctx, v2, token="openapi", legacy=False, cors_origins=[])
            return app.openapi()
        finally:
            await ctx.close()
