"""The program store: built-in programs from YAML, custom programs in ``app_review_programs``.

Built-in programs are read-only and always come from ``builtins/*.yaml``, so a
code upgrade changes them without a data migration. Custom programs are
validated exactly like built-ins (scales, chair rule, persona files) and
stored as canonical JSON. A custom program may not reuse a built-in id.
"""

from __future__ import annotations

import json
from typing import Any

from apps.review.programs.cache import program_cache
from apps.review.programs.loader import builtin_program_ids, validate_program
from apps.review.programs.models import Program
from protoneo.sdk import Conflict, KernelContext, NotFound, ValidationFailed, now_iso

__all__ = ["ProgramStore"]

APP = "review"


class ProgramStore:
    """Programs visible to the review app. Construct per use; it holds only the context.

    Reads go through the context's ``ProgramCache``.
    """

    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._tables = ctx.store.app(APP)
        self._cache = program_cache(ctx)

    async def list(self) -> list[Program]:
        """Built-in programs, then custom programs by id."""
        builtins = [self._cache.builtin(pid) for pid in builtin_program_ids()]
        rows = await self._tables.fetchall(
            "SELECT body FROM app_review_programs ORDER BY program_id"
        )
        return [*builtins, *(self._decode(r["body"]) for r in rows)]

    async def get(self, program_id: str) -> Program:
        if program_id in builtin_program_ids():
            return self._cache.builtin(program_id)
        row = await self._tables.fetchone(
            "SELECT body FROM app_review_programs WHERE program_id = ?", (program_id,)
        )
        if row is None:
            raise NotFound(f"no program {program_id!r}")
        return self._decode(row["body"])

    async def create(self, data: dict[str, Any]) -> Program:
        """Validate and store a new custom program."""
        program = self._custom(data)
        if program.program_id in builtin_program_ids():
            raise Conflict(f"{program.program_id!r} is a built-in program id")
        stamp = now_iso()
        async with self._ctx.store.tx() as tx:
            exists = await self._tables.fetchone(
                "SELECT 1 FROM app_review_programs WHERE program_id = ?",
                (program.program_id,), tx=tx,
            )  # fmt: skip
            if exists is not None:
                raise Conflict(f"program {program.program_id!r} already exists")
            await self._tables.execute(
                tx,
                "INSERT INTO app_review_programs "
                "(program_id, name, kind, body, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                (program.program_id, program.name, program.kind, _encode(program), stamp, stamp),
            )
        return program

    async def update(self, program_id: str, data: dict[str, Any]) -> Program:
        """Replace a custom program. Built-ins are read-only: clone one first.

        The stored status wins over the body's, so only ``confirm`` confirms a draft.
        """
        if program_id in builtin_program_ids():
            raise Conflict(f"{program_id!r} is a built-in program; clone it to change it")
        current = await self.get(program_id)
        program = self._custom({
            **data, "program_id": data.get("program_id", program_id), "status": current.status,
        })  # fmt: skip
        if program.program_id != program_id:
            raise ValidationFailed(
                f"program_id {program.program_id!r} in the body differs from {program_id!r}"
            )
        async with self._ctx.store.tx() as tx:
            changed = await self._tables.execute(
                tx,
                "UPDATE app_review_programs SET name = ?, kind = ?, body = ?, updated_at = ? "
                "WHERE program_id = ?",
                (program.name, program.kind, _encode(program), now_iso(), program_id),
            )
        if changed == 0:
            raise NotFound(f"no program {program_id!r}")
        return program

    async def confirm(self, program_id: str) -> Program:
        """Mark a draft program confirmed by a human. Confirming twice is a no-op."""
        program = await self.get(program_id)
        if program.status == "confirmed":
            return program
        confirmed = program.model_copy(update={"status": "confirmed"})
        async with self._ctx.store.tx() as tx:
            await self._tables.execute(
                tx,
                "UPDATE app_review_programs SET body = ?, updated_at = ? WHERE program_id = ?",
                (_encode(confirmed), now_iso(), program_id),
            )
        return confirmed

    async def clone(self, program_id: str, new_id: str, name: str | None) -> Program:
        """Copy any program, built-in or custom, into a new custom program."""
        original = await self.get(program_id)
        data = original.model_dump(mode="json")
        data.update(program_id=new_id, name=name or f"{original.name} (copy)")
        return await self.create(data)

    def _custom(self, data: dict[str, Any]) -> Program:
        return validate_program({**data, "source": "custom"}, origin="program")

    def _decode(self, body: str) -> Program:
        return self._cache.body(body, _decode)


def _decode(body: str) -> Program:
    return validate_program(json.loads(body), origin="stored program")


def _encode(program: Program) -> str:
    return json.dumps(program.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
