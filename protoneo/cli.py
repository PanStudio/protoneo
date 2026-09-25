"""ProtoNeo CLI entry point.

``protoneo <command> ...`` runs a command registered under the ``protoneo.cli``
entry-point group. An entry point is either an object with ``name``,
``add_arguments(parser)`` and ``run(args) -> int``, or a callable
``register(subparsers)`` that adds its own parser and sets ``run`` as the
parser default. The kernel discovers commands through package metadata only,
so it never imports an app by name.

``protoneo serve`` is a kernel built-in and starts the local server. The bare
``protoneo`` (no command) is a deprecated alias for it.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import EntryPoint, entry_points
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


def main() -> None:
    argv = sys.argv[1:]
    if argv and argv[0] == "serve":
        sys.exit(serve_main(argv[1:]))
    code = run_command(argv)
    if code is not None:
        sys.exit(code)
    print("protoneo: the bare command is deprecated; use `protoneo serve`", file=sys.stderr)
    sys.exit(serve_main(argv))


if __name__ == "__main__":
    main()
