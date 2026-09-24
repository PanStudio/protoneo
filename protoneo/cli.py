"""ProtoNeo CLI entry point.

``protoneo <command> ...`` runs a command registered under the ``protoneo.cli``
entry-point group. An entry point is either an object with ``name``,
``add_arguments(parser)`` and ``run(args) -> int``, or a callable
``register(subparsers)`` that adds its own parser and sets ``run`` as the
parser default. The kernel discovers commands through package metadata only,
so it never imports an app by name.

Without a registered command, ``protoneo`` boots the kernel with all registered
applications and starts the HTTP server (the v0.2 behavior, until S1.14).
"""

from __future__ import annotations

import argparse
import importlib
import os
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


def _load_app_manifest(spec: str) -> Any:
    """Load an AppManifest from module:attribute without kernel app imports."""
    from protoneo.config.schema import AppManifest

    module_name, sep, attr = spec.partition(":")
    if not sep or not module_name or not attr:
        raise SystemExit(f"Invalid --app spec {spec!r}; expected module:attribute")
    manifest = getattr(importlib.import_module(module_name), attr)
    if not isinstance(manifest, AppManifest):
        raise SystemExit(f"{spec!r} did not resolve to an AppManifest")
    return manifest


def _app_specs() -> list[str]:
    return [s.strip() for s in os.getenv("PROTONEO_APPS", "").split(",") if s.strip()]


def create_cli_app() -> Any:
    """Importable factory so reload workers use the same application selection."""
    from protoneo.api.app import create_app
    from protoneo.config.schema import ProtoNeoConfig

    specs = _app_specs()
    if specs:
        manifests = [_load_app_manifest(spec) for spec in dict.fromkeys(specs)]
    else:
        found = sorted(entry_points(group="protoneo.apps"), key=lambda e: e.name)
        manifests = [entry.load() for entry in found]
    return create_app(ProtoNeoConfig.from_env(), apps=manifests)


def serve_legacy(argv: Sequence[str]) -> None:
    """Boot the kernel with registered applications and start the HTTP server."""
    parser = argparse.ArgumentParser(description="ProtoNeo deliberation kernel")
    parser.add_argument(
        "--host", default=os.getenv("PROTONEO_HOST", "0.0.0.0"), help="Bind address"
    )
    parser.add_argument(
        "--port", type=int, default=os.getenv("PROTONEO_PORT", "5002"), help="Port"
    )
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload")
    parser.add_argument(
        "--app", action="append", default=[], metavar="MODULE:ATTR",
        help="App manifest to mount; may also be set via PROTONEO_APPS",
    )  # fmt: skip
    args = parser.parse_args(list(argv))

    import uvicorn

    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if args.app:
        os.environ["PROTONEO_APPS"] = ",".join(dict.fromkeys([*_app_specs(), *args.app]))
    uvicorn.run(
        "protoneo.cli:create_cli_app", factory=True, host=args.host, port=args.port,
        reload=args.reload,
    )  # fmt: skip


def main() -> None:
    argv = sys.argv[1:]
    code = run_command(argv)
    if code is not None:
        sys.exit(code)
    serve_legacy(argv)


if __name__ == "__main__":
    main()
