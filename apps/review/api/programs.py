"""Program routes and the casting preview, mounted at ``/api/v1/apps/review``.

GET  /programs                     built-in then custom programs
POST /programs                     create a custom program (201)
GET  /programs/{id}
PUT  /programs/{id}                replace a custom program; a built-in is 409
POST /programs/{id}/clone          {program_id, name?} → new custom program (201)
POST /programs/import              {program_id, form_text, cfp_text? | cfp_url?, base?, name?}
                                   → draft (201)
POST /programs/{id}/confirm        a human confirms a draft program; launch refuses drafts (409)
GET  /programs/{id}/casting        seats, models and diversity warnings on the lineup;
                                   ?role= also names the seats that work after the panel
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from apps.review.judge import JUDGE_ROLE, judge_enabled
from apps.review.programs import Program
from apps.review.programs.cfp import load_cfp
from apps.review.programs.importer import import_program
from apps.review.programs.store import ProgramStore
from apps.review.reports import TEMPLATES, reports_for_role
from apps.review.reports.author_report import WRITER_ROLE
from apps.review.reports.reviewer_report import REVIEWER_REPORT
from protoneo.sdk import Conflict, KernelContext, Lineup, NotFound, ValidationFailed

__all__ = [
    "CastingPreview",
    "CloneRequest",
    "ImportRequest",
    "SeatPreview",
    "casting_preview",
    "programs_router",
]


class CloneRequest(BaseModel):
    program_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    name: str | None = None


class ImportRequest(BaseModel):
    program_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    form_text: str = Field(min_length=1)
    cfp_text: str | None = None
    cfp_url: str | None = Field(default=None, pattern=r"^https?://\S+$", max_length=2000)
    """A public call for papers the server fetches; give it or ``cfp_text``, not both.
    The URL is kept as the program's origin."""
    base: str = "adaptive_venue"
    name: str | None = None


class SeatPreview(BaseModel):
    role_id: str
    display_role: str
    capabilities: list[str]
    lineup_role: str
    model_key: str
    route: str
    family: str
    node: str
    thinking: bool
    locality: str


class CastingPreview(BaseModel):
    program_id: str
    lineup: str
    seats: list[SeatPreview]
    panel_families: list[str]
    min_model_families: int
    warnings: list[str]
    after: list[SeatPreview] = []
    """The seats that work once the panel is done: the report writer, and the judge that
    audits a reviewer's report. Both read the submission, so where they run is part of
    what a launch sends where."""


def _seat(
    ctx: KernelContext,
    lineup: Lineup,
    role_id: str,
    display_role: str,
    capabilities: list[str],
    lineup_role: str,
) -> SeatPreview:
    b = lineup.resolve(lineup_role)
    return SeatPreview(
        role_id=role_id, display_role=display_role, capabilities=capabilities,
        lineup_role=lineup_role, model_key=b.model_key, route=b.route, family=b.family,
        node=b.node, thinking=b.thinking, locality=ctx.llm.capabilities(b.route).locality,
    )  # fmt: skip


def _after_panel(
    ctx: KernelContext, lineup: Lineup, program: Program, role: str | None
) -> list[SeatPreview]:
    """The writer of the report a job in ``role`` builds and, for a reviewer report, the
    judge; with no role, every report the program lists."""
    reports = (
        reports_for_role(program, role) if role
        else [t for t in program.reports if t in TEMPLATES]
    )  # fmt: skip
    wanted = [(WRITER_ROLE, "Report writer", "write")] if reports else []
    if REVIEWER_REPORT in reports and judge_enabled(lineup):
        wanted.append((JUDGE_ROLE, "Judge", "audit"))
    seats: list[SeatPreview] = []
    for lineup_role, name, capability in wanted:
        try:
            seats.append(_seat(ctx, lineup, lineup_role, name, [capability], lineup_role))
        except NotFound:
            continue
    return seats


def casting_preview(
    ctx: KernelContext, program: Program, role: str | None = None
) -> CastingPreview:
    """What a launch of ``program`` would run on, without creating anything."""
    lineup = _lineup(ctx)
    seats: list[SeatPreview] = []
    for role_spec in program.panel:
        try:
            seats.append(_seat(
                ctx, lineup, role_spec.role_id, role_spec.display_role,
                sorted(role_spec.capabilities), role_spec.lineup_role,
            ))  # fmt: skip
        except NotFound as exc:
            raise ValidationFailed(
                f"lineup {lineup.name!r} has no role {role_spec.lineup_role!r} for seat "
                f"{role_spec.role_id!r}", errors=[exc.detail],
            ) from exc  # fmt: skip
    families = sorted({s.family for s in seats if "assess" in s.capabilities})
    warnings: list[str] = []
    if len(families) < program.min_model_families:
        noun = "family" if len(families) == 1 else "families"
        warnings.append(
            f"the panel uses {len(families)} model {noun} ({', '.join(families)}); "
            f"the program asks for at least {program.min_model_families}"
        )
    return CastingPreview(
        program_id=program.program_id, lineup=lineup.name,
        seats=seats, panel_families=families,
        min_model_families=program.min_model_families, warnings=warnings,
        after=_after_panel(ctx, lineup, program, role),
    )  # fmt: skip


def _lineup(ctx: KernelContext) -> Lineup:
    if ctx.lineup is None:
        raise Conflict("no lineup is configured: set PROTONEO_LINEUP or start with --lineup")
    return ctx.lineup


def programs_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter()

    @router.get("/programs")
    async def list_programs() -> list[Program]:
        return await ProgramStore(ctx).list()

    @router.post("/programs", status_code=201)
    async def create_program(body: Program) -> Program:
        return await ProgramStore(ctx).create(body.model_dump(mode="json"))

    @router.get("/programs/{program_id}")
    async def get_program(program_id: str) -> Program:
        return await ProgramStore(ctx).get(program_id)

    @router.put("/programs/{program_id}")
    async def update_program(program_id: str, body: Program) -> Program:
        return await ProgramStore(ctx).update(program_id, body.model_dump(mode="json"))

    @router.post("/programs/import", status_code=201)
    async def import_program_route(body: ImportRequest) -> Program:
        if body.cfp_text and body.cfp_url:
            raise ValidationFailed(
                "give the call for papers as text or as a URL, not both",
                errors=["cfp_url: leave empty when cfp_text is given"],
            )
        cfp_text = body.cfp_text
        if body.cfp_url:
            cfp_text = await load_cfp(body.cfp_url, transport=ctx.http_transport)
        result = await import_program(
            ctx, program_id=body.program_id, form_text=body.form_text, cfp_text=cfp_text,
            cfp_ref=body.cfp_url, base=body.base, name=body.name,
        )  # fmt: skip
        return result.program

    @router.post("/programs/{program_id}/confirm")
    async def confirm_program(program_id: str) -> Program:
        return await ProgramStore(ctx).confirm(program_id)

    @router.post("/programs/{program_id}/clone", status_code=201)
    async def clone_program(program_id: str, body: CloneRequest) -> Program:
        return await ProgramStore(ctx).clone(program_id, body.program_id, body.name)

    @router.get("/programs/{program_id}/casting")
    async def program_casting(program_id: str, role: str | None = None) -> CastingPreview:
        return casting_preview(ctx, await ProgramStore(ctx).get(program_id), role)

    return router
