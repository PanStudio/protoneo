"""``protoneo serve``: the local server (architecture §17, D-11).

Binds loopback by default. A non-loopback address needs ``--allow-remote``.
One ``KernelContext`` is built on the server's event loop, apps are
discovered from ``--app``, ``PROTONEO_APPS`` or the ``protoneo.apps``
entry points (v2 and legacy manifests alike), and the access URL with the
token is printed once.
"""

from __future__ import annotations

import argparse
import asyncio
import gc
import importlib
import ipaddress
import os
import socket
import sys
from collections.abc import Sequence
from importlib.metadata import entry_points
from typing import TYPE_CHECKING, Any

from protoneo.core.errors import ProtoNeoError

if TYPE_CHECKING:
    import uvicorn

    from protoneo.llm.gateway_claude_sdk import ClaudeSdkGateway
    from protoneo.runtime.context import KernelContext

__all__ = ["add_serve_arguments", "discover_manifests", "is_loopback", "serve"]

APPS_GROUP = "protoneo.apps"


def add_serve_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", help="TOML config file")
    parser.add_argument("--data-root", type=str, help="Directory for mutable state")
    parser.add_argument("--provider-url", help="OpenAI-compatible model endpoint")
    parser.add_argument(
        "--show-config", action="store_true", help="Print effective non-secret config"
    )
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        default=None,
        help="Allow binding a non-loopback address",
    )
    parser.add_argument(
        "--app", action="append", default=None, metavar="MODULE:ATTR",
        help="App manifest to mount (repeatable); also PROTONEO_APPS",
    )  # fmt: skip
    parser.add_argument("--lineup", default=None, help="Lineup name (default PROTONEO_LINEUP)")


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _load_manifest(spec: str) -> Any:
    module_name, sep, attr = spec.partition(":")
    if not sep or not module_name or not attr:
        raise SystemExit(f"invalid app spec {spec!r}; expected module:attribute")
    manifest = getattr(importlib.import_module(module_name), attr)
    if not all(hasattr(manifest, a) for a in ("name", "display_name", "version")):
        raise SystemExit(f"{spec!r} did not resolve to an app manifest")
    return manifest


def discover_manifests(specs: Sequence[str]) -> list[Any]:
    """Manifests named by ``specs`` and ``PROTONEO_APPS``, else every ``protoneo.apps`` entry."""
    env = [s.strip() for s in os.getenv("PROTONEO_APPS", "").split(",") if s.strip()]
    chosen = list(dict.fromkeys(specs or env))
    if chosen:
        return [_load_manifest(spec) for spec in chosen]
    found = sorted(entry_points(group=APPS_GROUP), key=lambda e: e.name)
    return [entry.load() for entry in found]


def serve(args: argparse.Namespace) -> int:
    from pydantic import ValidationError

    from protoneo.api.settings import load_settings

    try:
        supplied = vars(args).copy()
        supplied["apps"] = supplied.pop("app", None)
        settings = load_settings(supplied)
    except (ValueError, OSError, ValidationError) as exc:
        print(f"protoneo serve: invalid configuration: {exc}", file=sys.stderr)
        return 2
    if getattr(args, "show_config", False):
        print(settings.model_dump_json(indent=2))
        return 0
    args.host, args.port = settings.host, settings.port
    args.allow_remote, args.app = settings.allow_remote, settings.apps
    # The lineup Settings last made active wins, so a switch from the UI survives a restart.
    from protoneo.llm.lineup_edit import read_active

    args.lineup = read_active(settings.data_root) or settings.lineup
    os.environ["PROTONEO_HOME"] = str(settings.data_root)
    os.environ["PROTONEO_APPS"] = ",".join(settings.apps)
    if settings.provider_url is not None:
        os.environ["LLM_BASE_URL"] = settings.provider_url
    if not 1 <= args.port <= 65535:
        print("protoneo serve: --port must be between 1 and 65535", file=sys.stderr)
        return 2
    if not is_loopback(args.host):
        if not args.allow_remote:
            print(
                f"protoneo serve: refusing to bind non-loopback address {args.host!r}. "
                "Anyone on the network could reach the server. "
                "Pass --allow-remote to bind it anyway.",
                file=sys.stderr,
            )
            return 2
        print(
            f"warning: binding {args.host}; the API is reachable from the network "
            "by anyone holding the token",
            file=sys.stderr,
        )
    try:
        from protoneo.store.lock import server_lock
        from protoneo.store.paths import protoneo_home

        with server_lock(protoneo_home()):
            asyncio.run(_serve(args))
    except KeyboardInterrupt:
        # Uvicorn re-raises the captured Ctrl+C after a graceful shutdown.
        return 0
    except ProtoNeoError as exc:
        print(f"protoneo serve: {exc.detail}", file=sys.stderr)
        for problem in getattr(exc, "errors", []):
            print(f"  - {problem}", file=sys.stderr)
        return 1
    return 0


def _freeze_heap() -> None:
    """Exempt everything alive once the server has started from the cycle collector.

    The kernel, the apps and what they load at startup are some 460,000
    objects that live as long as the server. Unfrozen, every full collection
    walks them all: a 300-600 ms stall every twenty or so requests. Frozen, a
    full collection walks only what came after.
    """
    gc.collect()
    gc.freeze()


def _server(config: uvicorn.Config) -> uvicorn.Server:
    import uvicorn

    class Server(uvicorn.Server):
        async def startup(self, sockets: list[socket.socket] | None = None) -> None:
            await super().startup(sockets=sockets)
            if self.started:
                _freeze_heap()

    return Server(config)


async def _ask_logins(ctx: KernelContext) -> None:
    """Ask the Claude CLI for its login, and for its models when logged in, as the server
    starts. The CLI takes a moment to answer; asked here, the first page finds the
    answer waiting instead of waiting for it.
    """

    async def ask(cli: ClaudeSdkGateway) -> None:
        if (await cli.status()).logged_in:
            await cli.models()

    await asyncio.gather(ask(ctx.claude_sdk), return_exceptions=True)


async def _serve(args: argparse.Namespace) -> None:
    import uvicorn

    from protoneo.api.auth import load_or_create_token
    from protoneo.api.factory import create_app, split_manifests
    from protoneo.runtime.context import build_context
    from protoneo.store.paths import protoneo_home

    home = protoneo_home()
    manifests = discover_manifests(args.app)
    v2, _ = split_manifests(manifests)
    # Served runs capture their LLM cassette unless PROTONEO_LLM_CACHE says otherwise (rule 14).
    ctx = await build_context(
        home, None, manifests=v2, lineup=args.lineup, degraded_ok=True,
        default_llm_cache="capture",
    )  # fmt: skip
    asking = asyncio.create_task(_ask_logins(ctx))
    try:
        token = load_or_create_token(home)
        app = create_app(ctx, manifests, token=token)
        shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
        shown = f"[{shown}]" if ":" in shown else shown
        print(f"ProtoNeo: http://{shown}:{args.port}/?token={token}", flush=True)
        config = uvicorn.Config(app, host=args.host, port=args.port, lifespan="on")
        await _server(config).serve()
    finally:
        asking.cancel()
        await ctx.close()
