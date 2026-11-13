"""ProtoNeo CLI entry point.

``protoneo <command> ...`` runs a command registered under the ``protoneo.cli``
entry-point group. An entry point is either an object with ``name``,
``add_arguments(parser)`` and ``run(args) -> int``, or a callable
``register(subparsers)`` that adds its own parser and sets ``run`` as the
parser default. The kernel discovers commands through package metadata only,
so it never imports an app by name.

``protoneo serve`` (the local server), ``protoneo run`` (one spec, events printed),
``protoneo openapi`` (the API document), ``protoneo data`` and ``protoneo
cassette`` (LLM cassette export and import) are kernel built-ins. The bare
``protoneo`` (no command) is a deprecated alias for ``protoneo serve``.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import EntryPoint, entry_points
from pathlib import Path
from typing import Any

COMMAND_GROUP = "protoneo.cli"


def _command_entry(name: str) -> EntryPoint | None:
    return next((ep for ep in entry_points(group=COMMAND_GROUP) if ep.name == name), None)


def _load_env() -> None:
    """Read ``.env`` from the working directory upward. Set variables win."""
    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(usecwd=True), override=False)


def run_command(argv: Sequence[str]) -> int | None:
    """Run the registered command named by ``argv[0]``, or return None if there is none."""
    if not argv or argv[0].startswith("-"):
        return None
    entry = _command_entry(argv[0])
    if entry is None:
        return None
    _load_env()
    command: Any = entry.load()
    parser = argparse.ArgumentParser(prog="protoneo")
    subparsers = parser.add_subparsers(dest="command", required=True)
    if callable(getattr(command, "run", None)):
        sub = subparsers.add_parser(command.name, help=getattr(command, "help", None))
        command.add_arguments(sub)
        sub.set_defaults(run=command.run)
    else:
        command(subparsers)
    args = parser.parse_args(list(argv))
    return int(args.run(args))


def serve_main(argv: Sequence[str]) -> int:
    """``protoneo serve [--host] [--port] [--allow-remote] [--app ...] [--lineup]``."""
    _load_env()
    from protoneo.api.serve import add_serve_arguments, serve

    parser = argparse.ArgumentParser(prog="protoneo serve", description="Start the local server")
    add_serve_arguments(parser)
    return serve(parser.parse_args(list(argv)))


def run_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="protoneo run", description="Ingest sources, run a spec and print its events"
    )
    parser.add_argument("spec", help="RunSpec YAML or JSON file")
    parser.add_argument(
        "--source", action="append", default=[], metavar="FILE",
        help="Source file to ingest (repeatable); replaces the spec's source_files",
    )  # fmt: skip
    parser.add_argument("--follow", action="store_true", help="Also stream model tokens")
    parser.add_argument("--lineup", default=None, help="Lineup name (default PROTONEO_LINEUP)")
    parser.add_argument("--model", default=None, help="Route for every AI participant")
    parser.add_argument(
        "--replay", default=None, metavar="CASSETTE", type=Path,
        help="Import CASSETTE and run offline in replay_strict: a request it lacks fails",
    )  # fmt: skip
    return parser


def run_main(argv: Sequence[str]) -> int:
    """``protoneo run <spec> [--source FILE ...] [--follow] [--lineup] [--model] [--replay]``."""
    _load_env()
    args = run_parser().parse_args(list(argv))
    if args.replay is not None and not args.replay.is_file():
        print(f"protoneo run: no cassette at {args.replay}", file=sys.stderr)
        return 2
    import asyncio

    from protoneo.api.v1.runner import run_spec

    try:
        return asyncio.run(run_spec(args))
    except KeyboardInterrupt:
        return 130


def openapi_main(argv: Sequence[str]) -> int:
    """``protoneo openapi``: print the server's OpenAPI document (no network, no token)."""
    argparse.ArgumentParser(prog="protoneo openapi").parse_args(list(argv))
    import asyncio
    import json

    from protoneo.api.v1.runner import openapi_document

    schema = asyncio.run(openapi_document())
    sys.stdout.write(json.dumps(schema, indent=2, sort_keys=True) + "\n")
    return 0


def data_main(argv: Sequence[str]) -> int:
    """Print the resolved state root and database location without creating them."""
    import json
    import os

    from protoneo.api.settings import load_settings
    from protoneo.store.paths import db_path

    parser = argparse.ArgumentParser(prog="protoneo data")
    parser.add_argument("--config")
    parser.add_argument("--data-root")
    args = parser.parse_args(list(argv))
    try:
        settings = load_settings(vars(args))
    except (ValueError, OSError) as exc:
        print(f"protoneo data: invalid configuration: {exc}", file=sys.stderr)
        return 2
    database = db_path({**os.environ, "PROTONEO_HOME": str(settings.data_root)})
    print(json.dumps({"data_root": str(settings.data_root), "database": str(database)}, indent=2))
    return 0


def cassette_main(argv: Sequence[str]) -> int:
    """``protoneo cassette export [RUN_ID] [--source SOURCE_ID] -o FILE`` or
    ``protoneo cassette import FILE``.

    Export writes the LLM cache rows recorded by RUN_ID or tagged with
    SOURCE_ID, such as reader exchanges on that source (all rows without
    either), as JSONL, gzipped when FILE ends in ``.gz``. Import loads a cassette into
    the store's cache; keys already cached keep their response.
    """
    parser = argparse.ArgumentParser(prog="protoneo cassette", description=cassette_main.__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    export = sub.add_parser("export", help="Write cached LLM responses as a cassette")
    export.add_argument("run_id", nargs="?", default=None, help="Rows this run recorded")
    export.add_argument(
        "--source", dest="source_id", default=None, metavar="SOURCE_ID",
        help="Rows tagged with this source, such as reader exchanges on it",
    )  # fmt: skip
    export.add_argument("-o", "--out", type=Path, required=True, metavar="FILE")
    load = sub.add_parser("import", help="Load a cassette into the LLM cache")
    load.add_argument("file", type=Path)
    args = parser.parse_args(list(argv))
    _load_env()
    import asyncio

    from protoneo.core.errors import ProtoNeoError

    try:
        print(asyncio.run(_cassette(args)))
    except (ProtoNeoError, OSError, ValueError) as exc:
        print(f"protoneo cassette: {exc}", file=sys.stderr)
        return 1
    return 0


async def _cassette(args: argparse.Namespace) -> str:
    from protoneo.llm.cache import export_cassette, import_cassette
    from protoneo.store import Store
    from protoneo.store.paths import db_path

    store = await Store.open(db_path())
    try:
        if args.action == "export":
            count = await export_cassette(
                store, args.out, run_id=args.run_id, source_id=args.source_id
            )
            return f"exported {count} responses to {args.out}"
        count = await import_cassette(store, args.file)
        return f"imported {count} new responses from {args.file}"
    finally:
        await store.close()


_BUILTINS = {
    "serve": serve_main, "run": run_main, "openapi": openapi_main, "data": data_main,
    "cassette": cassette_main,
}  # fmt: skip


def main() -> None:
    argv = sys.argv[1:]
    if argv and argv[0] in _BUILTINS:
        sys.exit(_BUILTINS[argv[0]](argv[1:]))
    code = run_command(argv)
    if code is not None:
        sys.exit(code)
    print("protoneo: the bare command is deprecated; use `protoneo serve`", file=sys.stderr)
    sys.exit(serve_main(argv))


if __name__ == "__main__":
    main()
