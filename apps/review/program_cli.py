"""``protoneo review program``: import, confirm, list and show review programs.

protoneo review program import --cfp <url-or-file> --form <file> [--id ID] [--base ID]
protoneo review program confirm <id>
protoneo review program list
protoneo review program show <id> [--json]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from apps.review.manifest import manifest
from apps.review.programs import Program
from apps.review.programs.cfp import load_cfp
from apps.review.programs.importer import import_program
from apps.review.programs.store import ProgramStore
from protoneo.sdk import Conflict, KernelContext, NotFound, ValidationFailed, open_kernel

__all__ = ["program_main", "render_program"]


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--lineup", default=None, help="lineup name (or PROTONEO_LINEUP)")
    parser = argparse.ArgumentParser(prog="protoneo review program")
    sub = parser.add_subparsers(dest="action", required=True)
    imp = sub.add_parser(
        "import", parents=[common], help="import a draft program from a CFP and a review form"
    )
    imp.add_argument("--cfp", default=None, help="call for papers: URL or file")
    imp.add_argument("--form", required=True, type=Path, help="Linklings offline review form")
    imp.add_argument("--id", dest="program_id", required=True, help="new program id")
    imp.add_argument("--base", default="adaptive_venue", help="program giving panel and protocol")
    imp.add_argument("--name", default=None, help="program name (default: from the CFP)")
    imp.add_argument("--seed", type=int, default=0, help="seed for the mapping call")
    sub.add_parser("list", parents=[common], help="list programs")
    show = sub.add_parser("show", parents=[common], help="show one program")
    show.add_argument("program_id")
    show.add_argument("--json", action="store_true", help="print the program as JSON")
    confirm = sub.add_parser("confirm", parents=[common], help="confirm a draft program for use")
    confirm.add_argument("program_id")
    return parser


def program_main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    try:
        return asyncio.run(_main(args))
    except (NotFound, Conflict, ValidationFailed) as exc:
        print(f"review program: {exc}", file=sys.stderr)
        for err in getattr(exc, "errors", None) or []:
            print(f"  - {err}", file=sys.stderr)
        return 1


async def _main(args: argparse.Namespace) -> int:
    ctx = await open_kernel(policies={}, manifests=[manifest], lineup=args.lineup)
    try:
        store = ProgramStore(ctx)
        if args.action == "list":
            for p in await store.list():
                print(f"{p.program_id:24} {p.status:9} {p.kind:10} {p.name}")
        elif args.action == "show":
            program = await store.get(args.program_id)
            dumped = json.dumps(program.model_dump(mode="json"), indent=2, ensure_ascii=False)
            print(dumped if args.json else render_program(program))
        elif args.action == "confirm":
            program = await store.confirm(args.program_id)
            print(f"{program.program_id}: {program.status}")
        else:
            await _import(ctx, args)
    finally:
        await ctx.close()
    return 0


async def _import(ctx: KernelContext, args: argparse.Namespace) -> None:
    form = args.form.expanduser()
    if not form.is_file():
        raise NotFound(f"review form not found: {form}")
    cfp_text = await load_cfp(args.cfp, transport=ctx.http_transport) if args.cfp else None
    result = await import_program(
        ctx, program_id=args.program_id, form_text=form.read_text(encoding="utf-8"),
        cfp_text=cfp_text, cfp_ref=args.cfp, base=args.base, name=args.name, seed=args.seed,
    )  # fmt: skip
    p = result.program
    print(
        f"imported {p.program_id} ({p.status}) with {len(p.criteria)} criteria using "
        f"{result.model} in {result.seconds:.1f}s ({result.attempts} attempt(s)); "
        f"confirm with: protoneo review program confirm {p.program_id}",
        file=sys.stderr,
    )
    print(render_program(p))


def render_program(p: Program) -> str:
    """A plain-text view of a program for the human who confirms it."""
    lines = [f"{p.name} ({p.program_id})", f"status: {p.status}   kind: {p.kind}"]
    lines.append(f"panel: {', '.join(r.role_id for r in p.panel)}   protocol: {p.protocol.name}")
    if p.venue:
        v = p.venue
        refs = "count toward" if v.references_count_toward_limit else "excluded from"
        lines += ["", f"venue: {v.name}", f"  page limit: {v.page_limit} (references {refs} it)"]
        lines.append(f"  double-blind: {'yes' if v.double_blind else 'no'}")
        need = [
            w
            for w, on in (
                ("a DOI or link", v.references_need_link),
                ("all author names", v.references_need_all_authors),
            )
            if on
        ]
        lines.append(f"  every reference needs: {' and '.join(need) or 'nothing stated'}")
        lines += ["  topics:"] + [f"    - {t.split(': ', 1)[0]}" for t in v.topics]
        lines += ["  assessment aspects:"] + [f"    - {_first(a)}" for a in v.assessment_aspects]
        lines += ["  submission rules:"] + [f"    - {r}" for r in v.submission_rules]
    lines += ["", "criteria:"]
    for c in p.criteria:
        lines.append(f"  {c.criterion_id} [{c.scale.kind}, {c.decision_rule}]: {c.title}")
        lines.append(f"    {c.description}")
        for value in c.scale.levels() or []:
            label = c.scale.label_for(value)
            lines.append(f"      {value!s:>5} = {label}" if label else f"      {value}")
    if p.review_form:
        lines += ["", f"form fields ({p.review_form.format}):"]
        for f in p.review_form.fields:
            ref = f" -> {f.ref}" if f.ref else ""
            needed = "required" if f.required else "optional"
            lines.append(f"  {f.field_id:30} {f.kind:7} {needed:8} {f.source}{ref}")
            if f.values:
                lines.append(f"    values: {f.values}")
    if p.origin:
        lines += ["", f"imported with {p.origin.model}; form source {p.origin.form_source_id}"]
        for fid, cites in p.origin.evidence.items():
            lines += [f'  {fid}: "{cite.quote}" [{cite.status}]' for cite in cites]
    return "\n".join(lines)


def _first(text: str) -> str:
    return text.split(". ", 1)[0]
