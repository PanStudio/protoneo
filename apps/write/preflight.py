"""Pin PanCode's route and writing agent before launching an editing turn."""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from apps.write.agent import _LOCAL_TOOLS
from apps.write.errors import AgentUnavailable
from apps.write.models import WriterView
from protoneo.sdk import KernelContext, ValidationFailed

# PanWrite's revision writer, used when it is installed and the turn names none.
DEFAULT_WRITER = "panwrite-section-writer"
# The writer name that asks for PanCode's main agent in change mode.
MAIN_AGENT = "main"
# How much of a failed call's stderr an error carries.
_STDERR_TAIL = 400
# The tools a dispatched writer may need: a main-agent turn's local read and edit, plus PanCode's
# in-process tools that navigate the workspace or record notes. Neither a shell nor the web is
# among them, so no writer can carry a manuscript off the machine.
_WRITER_TOOLS = frozenset(_LOCAL_TOOLS.split(",")) | {"code_nav", "context", "ledger", "limitation"}


@dataclass(frozen=True)
class AgentSelection:
    target_id: str
    model_id: str
    locality: str
    writer: str | None = None


def _local_writer(row: dict[str, Any]) -> bool:
    """Whether every tool the recipe requires or may use, each anyOf choice included, is local."""
    needs = row.get("toolRequirements")
    if not isinstance(needs, dict):
        return False
    names: list[object] = []
    for entry in [*(needs.get("required") or []), *(needs.get("optional") or [])]:
        names += (entry.get("anyOf") or [None]) if isinstance(entry, dict) else [entry]
    return all(name in _WRITER_TOOLS for name in names)


def _endpoint_locality(url: object) -> str:
    if not isinstance(url, str):
        return "cloud"
    parsed = urlsplit(url)
    host = parsed.hostname
    if parsed.scheme not in ("http", "https") or not host:
        return "cloud"
    if host in ("localhost", "localhost.localdomain"):
        return "local"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return "lan" if host.endswith((".local", ".lan", ".internal")) else "cloud"
    if address.is_loopback:
        return "local"
    return "lan" if address.is_private and not address.is_link_local else "cloud"


class AgentPreflight:
    def __init__(self, executable: str = "pancode") -> None:
        self.executable = executable

    async def _json(self, cwd: Path, *args: str) -> Any:
        try:
            process = await asyncio.create_subprocess_exec(
                self.executable, *args, cwd=cwd,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise AgentUnavailable("pancode is not installed or is missing from PATH") from exc
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=20)
        except (TimeoutError, asyncio.CancelledError) as exc:
            with contextlib.suppress(ProcessLookupError):
                process.kill()
            await process.wait()
            if isinstance(exc, asyncio.CancelledError):
                raise
            raise AgentUnavailable("pancode configuration inspection timed out") from exc
        if process.returncode != 0:
            tail = stderr.decode(errors="replace").strip()[-_STDERR_TAIL:]
            raise AgentUnavailable(f"pancode {args[0]} failed" + (f": {tail}" if tail else ""))
        try:
            return json.loads(stdout)
        except ValueError as exc:
            raise AgentUnavailable("pancode returned invalid JSON") from exc

    async def writers(self, cwd: Path) -> tuple[list[WriterView], str]:
        """Recipes that edit a workspace with local tools only, and the writer a turn defaults to.

        The default is PanWrite's section writer when it is among them, else the main agent.
        """
        rows = await self._json(cwd, "agents", "list", "--json")
        found = [
            WriterView(
                id=row["id"], name=str(row.get("name") or row["id"]),
                description=str(row.get("description", "")),
            )
            for row in (rows if isinstance(rows, list) else [])
            if isinstance(row, dict) and isinstance(row.get("id"), str)
            and row.get("capabilityClass") == "workspace-edit" and _local_writer(row)
        ]
        default = DEFAULT_WRITER if any(w.id == DEFAULT_WRITER for w in found) else MAIN_AGENT
        return found, default

    async def _writer(self, cwd: Path, requested: str | None) -> str | None:
        if requested == MAIN_AGENT:
            return None
        found, default = await self.writers(cwd)
        chosen = default if requested is None else requested
        if chosen == MAIN_AGENT:
            return None
        if chosen not in {writer.id for writer in found}:
            raise ValidationFailed(f"pancode has no workspace-editing agent {chosen!r}")
        return chosen

    async def resolve(
        self, ctx: KernelContext, cwd: Path, writer: str | None = None
    ) -> AgentSelection:
        # The first failure cancels the other calls, and each cancelled call kills its pancode.
        try:
            async with asyncio.TaskGroup() as group:
                planned = group.create_task(self._json(
                    cwd, "run", "--dry-run", "--output-format", "json", "--cwd", str(cwd),
                    "--", "preflight",
                ))
                listed = group.create_task(self._json(cwd, "connections", "--json"))
                picked = group.create_task(self._writer(cwd, writer))
        except ExceptionGroup as failed:
            raise failed.exceptions[0] from None
        plan, data, chosen = planned.result(), listed.result(), picked.result()
        route = plan.get("plan", {}).get("route") if isinstance(plan, dict) else None
        if not isinstance(route, dict) or not isinstance(route.get("connection"), str):
            raise AgentUnavailable("pancode has no effective chat route")
        connection, model = route["connection"], route.get("model")
        if not isinstance(model, str) or not model:
            raise AgentUnavailable("pancode has no effective model")
        row = next(
            (row for row in data.get("connections", []) if isinstance(row, dict)
             and isinstance(row.get("connection"), dict)
             and row["connection"].get("id") == connection),
            None,
        ) if isinstance(data, dict) else None
        if row is None:
            raise AgentUnavailable(f"pancode connection {connection!r} is unavailable")
        runtime = row.get("runtime")
        if not isinstance(runtime, dict):
            runtime = {}
        locality = _endpoint_locality(row["connection"].get("url"))
        if row.get("tier") in ("cloud", "subscription") or runtime.get("kind") != "http":
            locality = "cloud"
        if locality != "cloud" and row.get("tier") == "protocol":
            # A LAN proxy may forward to a hosted model. Require the same route
            # to be declared in ProtoNeo's local lineup before trusting it.
            lineup = ctx.lineup.model_infos() if ctx.lineup is not None else {}
            if model not in lineup or ctx.llm.capabilities(model).locality == "cloud":
                locality = "cloud"
        return AgentSelection(
            target_id=connection, model_id=model, locality=locality, writer=chosen
        )
