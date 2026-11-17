"""The reviewer's worksheet (D-37): only the human's values reach the venue form."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from apps.review.jobs import JobStore
from apps.review.manifest import ReviewApp
from apps.review.programs import FormField, builtin_program_ids, load_program
from apps.review.queue import details as queue_details
from apps.review.queue.packets import Packet, PacketStore
from apps.review.worksheet import section_reviser
from apps.review.worksheet.model import panel_position
from apps.review.worksheet.service import Worksheets
from protoneo.api.factory import create_app
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import KernelContext, build_context
from protoneo.sdk import NotFound, RunSpec, now_iso
from protoneo.sources.parsers import IngestOptions, parse

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
FORM = Path(__file__).parents[2] / "fixtures" / "forms" / "linklings_synthetic.txt"
PREFIX = "/api/v1/apps/review"
MERIT = ["1. REJECT: The paper should not appear.", "2. BORDERLINE: The paper could go either way.",
         "3. ACCEPT: The paper should appear."]  # fmt: skip
Responder = Callable[[LLMRequest], dict[str, Any] | str]


def _with_revision(respond: Responder) -> Responder:
    def answer(req: LLMRequest) -> dict[str, Any] | str:
        text = "\n".join(m.content for m in req.messages)
        if req.tags.get("kind") == "write" and "reviewer's request" in text:
            return {"body_md": "Revised strengths, as asked.", "citations": []}
        return respond(req)

    return answer


def _with_holdout(respond: Responder) -> Responder:
    """The skeptic stays at the top of readiness, so the split survives to the end."""

    def answer(req: LLMRequest) -> dict[str, Any] | str:
        out = respond(req)
        if req.tags.get("kind") == "assess" and req.tags.get("participant_id") == "p_skeptic":
            assert isinstance(out, dict)
            for score in out["scores"]:
                if score["criterion_id"] == "readiness":
                    score["value"] = 3
        return out

    return answer


def _review_form() -> dict[str, Any]:
    return {
        "format": "linklings",
        "fields": [
            {"field_id": "strengths", "question": "Strengths", "kind": "text", "required": True,
             "source": "section", "ref": "strengths"},
            {"field_id": "committee", "question": "Comments for the Committee", "kind": "text",
             "required": False, "source": "section", "ref": "committee"},
            {"field_id": "overall_merit", "question": "Overall Merit", "kind": "choice",
             "required": True, "source": "criterion", "ref": "readiness", "options": MERIT,
             "values": [1, 2, 3]},
            {"field_id": "expertise", "question": "Reviewer Expertise", "kind": "choice",
             "required": True, "source": "human",
             "options": ["1. Some familiarity", "2. Expert"]},
        ],
    }  # fmt: skip


async def _context(home: Path, respond: Responder, review: ReviewApp) -> KernelContext:
    return await build_context(
        home, ScriptedLLM(default=respond), manifests=[review.manifest()],
        lineup="synthetic", parse_fn=parse,
    )  # fmt: skip


async def _finished_job(
    ctx: KernelContext, client: httpx.AsyncClient, program_id: str = "syn_venue"
) -> str:
    assert "self_check" in builtin_program_ids()
    program = load_program("self_check").model_dump(mode="json") | {
        "program_id": program_id, "name": "Synthetic venue", "kind": "venue", "source": "custom",
        "reports": ["author_report", "reviewer_report"], "review_form": _review_form(),
    }  # fmt: skip
    made = await client.post(f"{PREFIX}/programs", json=program)
    assert made.status_code == 201, made.text
    source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
    body = {"source_ids": [source.source_id], "program_id": program_id, "role": "reviewer"}
    job = (await client.post(f"{PREFIX}/jobs", json=body)).json()
    review_worker = ctx.app_state["review"]
    for _ in range(10):
        await ctx.runs.executor.wait(job["run_id"])
        run = await ctx.store.runs.get(job["run_id"])
        assert run is not None
        if run.status in ("completed", "failed", "cancelled"):
            break
    await review_worker.idle()
    return str(job["job_id"])


@pytest.mark.asyncio
async def test_form_is_the_reviewers_until_export(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch, review_responder: Responder
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    review = ReviewApp()
    ctx = await _context(lineup_home, _with_revision(review_responder), review)
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:  # fmt: skip
                job_id = await _finished_job(ctx, client)
                url = f"{PREFIX}/jobs/{job_id}/worksheet"

                records: list[str] = []
                read_record = ctx.runs.record

                async def counted(run_id: str) -> Any:
                    records.append(run_id)
                    return await read_record(run_id)

                with monkeypatch.context() as m:
                    m.setattr(ctx.runs, "record", counted)
                    sheet = (await client.get(url)).json()
                assert len(records) == 1  # one record read serves the whole worksheet
                fields = {f["field_id"]: f for f in sheet["fields"]}
                # Scores are blank with the panel's median beside them, text is a draft.
                merit = fields["overall_merit"]
                assert merit["value"] is None and merit["origin"] is None
                assert merit["panel_value"] in MERIT and merit["panel_spread"] is not None
                strengths = fields["strengths"]
                assert strengths["origin"] == "panel" and not strengths["confirmed"]
                assert strengths["value"]
                assert set(sheet["missing"]) == {"strengths", "overall_merit", "expertise"}
                assert sheet["status"] == "draft"

                refused = await client.post(f"{url}/export")
                assert refused.status_code == 422
                assert "Overall Merit" in refused.json()["detail"]

                # Your review as a document, at any stage: the panel's draft stays out of it.
                early = await client.get(f"{url}/document")
                assert early.status_code == 200, early.text
                assert early.headers["content-type"].startswith("text/markdown")
                assert "-your-review.md" in early.headers["content-disposition"]
                assert strengths["value"] not in early.text
                assert "3 required answers need you" in early.text

                # A send-back returns a suggestion and leaves the value alone.
                sent = await client.post(
                    f"{url}/fields/strengths/revise", json={"note": "Name the design."}
                )
                assert sent.status_code == 202, sent.text
                await section_reviser(ctx).idle()
                after = {f["field_id"]: f for f in (await client.get(url)).json()["fields"]}
                revised = after["strengths"]
                assert revised["suggestion"]["text"] == "Revised strengths, as asked."
                assert revised["suggestion"]["stale"] is False
                assert revised["value"] == strengths["value"] and not revised["confirmed"]
                # The send-back built its own template; the reviewer report did not change.
                job = (await client.get(f"{PREFIX}/jobs/{job_id}")).json()
                assert job["report"]["revision"] == (await ctx.reports.latest(
                    job["run_id"], "reviewer_report"
                )).revision  # type: ignore[union-attr]  # fmt: skip

                # Confirming a draft other than the one shown is refused.
                field = f"{url}/fields/strengths"
                other = await client.put(field, json={"confirmed": True, "draft_sha": "0" * 64})
                assert other.status_code == 409

                # An edit made while the writer worked makes its suggestion stale.
                mine = (await client.put(field, json={"value": "My own strengths."})).json()
                stale = next(f for f in mine["fields"] if f["field_id"] == "strengths")
                assert stale["suggestion"]["stale"] is True
                taken = await client.put(field, json={"value": stale["suggestion"]["text"]})
                assert taken.status_code == 409
                await client.post(f"{field}/revise", json={"note": "Name the design."})
                await section_reviser(ctx).idle()

                # Taking a fresh suggestion is an edit: the human owns it from there.
                taken = (await client.put(field, json={"value": "Revised strengths, as asked."}))
                strengths = next(f for f in taken.json()["fields"] if f["field_id"] == "strengths")
                assert strengths["origin"] == "you" and strengths["confirmed"]
                assert strengths["suggestion"] is None

                await client.put(f"{url}/fields/overall_merit", json={"value": MERIT[2]})
                almost = await client.put(f"{url}/fields/expertise", json={"value": "2. Expert"})
                assert almost.json()["status"] == "ready" and almost.json()["missing"] == []

                review = (await client.get(f"{url}/document")).text
                assert "Revised strengths, as asked." in review and MERIT[2] in review
                assert "need you" not in review and "## Comments for the Committee" in review
                pdf = await client.get(f"{url}/document", params={"format": "pdf"})
                assert pdf.headers["content-type"] == "application/pdf"
                assert pdf.content.startswith(b"%PDF")
                assert (await client.get(url)).json()["status"] == "ready"

                form_text = FORM.read_text(encoding="utf-8")
                await client.post(
                    f"{url}/form", json={"form_text": form_text, "submission": "syn001"}
                )
                done = await client.post(f"{url}/export")
                assert done.status_code == 200, done.text
                assert "syn001_offline_review.txt" in done.headers["content-disposition"]
                block = done.text.split("<<NEW REVIEW>>")
                ours = next(b for b in block if "(syn001)" in b)
                assert MERIT[2] in ours and "Revised strengths, as asked." in ours
                # No provenance, and the unconfirmed optional draft stays out of the file.
                assert "ProtoNeo" not in done.text and "The panel was split" not in done.text
                exported = (await client.get(url)).json()
                assert exported["status"] == "exported" and exported["export"]["current"]
                # The file and the document of the same answers carry the same snapshot id.
                snapshot = exported["export"]["snapshot"]
                assert ours.count("// Review snapshot") == 1 and snapshot in ours
                assert f"Review snapshot {snapshot}" in (await client.get(f"{url}/document")).text
                job = (await client.get(f"{PREFIX}/jobs/{job_id}")).json()
                assert job["review_done"] is True

                # A change after the export shows the file as stale until it is exported again.
                await client.put(f"{url}/fields/expertise", json={"value": "1. Some familiarity"})
                changed = (await client.get(url)).json()
                assert changed["status"] == "ready" and changed["export"]["current"] is False
                job = (await client.get(f"{PREFIX}/jobs/{job_id}")).json()
                assert job["review_done"] is False

                # The one-off fill takes the worksheet's answers, never the panel's drafts.
                forms = f"{PREFIX}/jobs/{job_id}/form"
                body = {"form_text": form_text, "submission": "syn002"}
                preview = (await client.post(f"{forms}/preview", json=body)).json()
                shown = {f["field_id"]: f for f in preview["fields"]}
                assert shown["strengths"]["origin"] == "human" and not shown["strengths"]["draft"]
                assert shown["committee"]["draft"] and preview["missing"] == []
                filled = (await client.post(forms, json=body)).json()
                theirs = next(b for b in filled["text"].split("<<NEW REVIEW>>") if "(syn002)" in b)
                assert "1. Some familiarity" in theirs and "Revised strengths" in theirs
                assert shown["committee"]["value"] not in filled["text"]
                assert (await client.get(url)).json()["export"]["current"] is True
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_rulings_checks_and_approval(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch, review_responder: Responder
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    review = ReviewApp()
    ctx = await _context(lineup_home, _with_holdout(review_responder), review)
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:  # fmt: skip
                job_id = await _finished_job(ctx, client)
                url = f"{PREFIX}/jobs/{job_id}/worksheet"
                sheet = (await client.get(url)).json()
                assert sheet["rulings"] == {} and sheet["checked"] == []
                assert sheet["approval"] is None and "criterion:readiness" in sheet["cruxes"]
                # Each seat's stance reads as an option of the form, so the camps can be drawn.
                rated = next(f for f in sheet["fields"] if f["field_id"] == "overall_merit")
                assert rated["criterion_id"] == "readiness"
                assert rated["seats"]["p_skeptic"] == MERIT[2]
                assert set(rated["seats"].values()) == {MERIT[1], MERIT[2]}

                # A crux the panel did not leave open, or a side it cannot take, is refused.
                none = await client.put(f"{url}/rulings/criterion:nowhere", json={"side": "higher"})
                assert none.status_code == 404
                crux = f"{url}/rulings/criterion:readiness"
                wrong = await client.put(crux, json={"side": "holds"})
                assert wrong.status_code == 422

                # Siding with a camp of the split score sets the rating in the same write.
                ruled = (await client.put(
                    f"{url}/rulings/criterion:readiness",
                    json={"side": "higher", "note": "The workload holds.", "value": MERIT[2]},
                )).json()  # fmt: skip
                assert ruled["rulings"]["criterion:readiness"]["side"] == "higher"
                merit = next(f for f in ruled["fields"] if f["field_id"] == "overall_merit")
                assert merit["value"] == MERIT[2] and merit["origin"] == "you"

                items = (await client.get(f"{url}/verify")).json()
                assert isinstance(items, list)
                checked = await client.put(f"{url}/checks/proof:s1", json={"done": True})
                assert checked.json()["checked"] == ["proof:s1"]
                bad = await client.put(f"{url}/checks/anything", json={"done": True})
                assert bad.status_code == 422

                early = await client.post(f"{url}/approve")
                assert early.status_code == 422
                listed = (await client.get(f"{PREFIX}/jobs")).json()
                assert next(j for j in listed if j["job_id"] == job_id)["review_done"] is False
                await client.put(f"{url}/fields/strengths", json={"confirmed": True})
                await client.put(f"{url}/fields/expertise", json={"value": "2. Expert"})
                # A required answer cleared while the signature is being made is not signed.
                checked_list = Worksheets._verify

                async def cleared_meanwhile(self: Worksheets, *args: Any) -> Any:
                    await client.put(f"{url}/fields/expertise", json={"value": None})
                    return await checked_list(self, *args)

                monkeypatch.setattr(Worksheets, "_verify", cleared_meanwhile)
                raced = await client.post(f"{url}/approve")
                monkeypatch.setattr(Worksheets, "_verify", checked_list)
                assert raced.status_code == 422 and "fields.expertise" in raced.text
                assert (await client.get(url)).json()["approval"] is None
                listed = (await client.get(f"{PREFIX}/jobs")).json()
                assert next(j for j in listed if j["job_id"] == job_id)["review_done"] is False
                await client.put(f"{url}/fields/expertise", json={"value": "2. Expert"})
                signed = (await client.post(f"{url}/approve")).json()
                assert signed["approval"]["current"] is True
                counts = signed["approval"]["counts"]
                assert counts["accepted"] == 1 and counts["rated"] == 2 and counts["ruled"] == 1
                # With no venue form to export, the signature is the last step: lists say done.
                listed = (await client.get(f"{PREFIX}/jobs")).json()
                assert next(j for j in listed if j["job_id"] == job_id)["review_done"] is True
                # The worksheet and the Papers row say so too, so the job asks nothing more.
                async def standing() -> Any:
                    got = await client.get(f"{PREFIX}/queue/details", params={"job_id": job_id})
                    return got.json()["details"][job_id]["worksheet"]

                assert signed["status"] == "exported"
                assert (await standing())["status"] == "exported"
                # A file of your answers passed on says it is the signed one.
                kept = (await client.get(f"{url}/document")).text
                assert "_Signed 2" in kept and "the answers your signature covers" in kept

                # The signed review lists the ticks: untick one and it asks to be signed again.
                def done() -> Any:
                    return next(j for j in listed if j["job_id"] == job_id)["review_done"]

                unticked = (await client.put(f"{url}/checks/proof:s1", json={"done": False})).json()
                assert unticked["approval"]["current"] is False and unticked["status"] == "ready"
                assert (await standing())["status"] == "ready"
                listed = (await client.get(f"{PREFIX}/jobs")).json()
                assert done() is False
                back = (await client.put(f"{url}/checks/proof:s1", json={"done": True})).json()
                assert back["approval"]["current"] is True and back["status"] == "exported"
                listed = (await client.get(f"{PREFIX}/jobs")).json()
                assert done() is True

                # Any change after signing shows; withdrawing the ruling is one.
                gone = (await client.put(
                    f"{url}/rulings/criterion:readiness", json={"side": None}
                )).json()  # fmt: skip
                assert gone["rulings"] == {} and gone["approval"]["current"] is False
                assert gone["status"] == "ready"
                assert (await standing())["status"] == "ready"
                changed = (await client.get(f"{url}/document")).text
                assert "then changed the review; sign again" in changed
                assert "the answers your signature covers" not in changed
                job = (await client.get(f"{PREFIX}/jobs/{job_id}")).json()
                assert job["review_done"] is False
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_queue_details_match_the_reads_they_stand_in_for(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch, review_responder: Responder
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    review = ReviewApp()
    ctx = await _context(lineup_home, _with_holdout(review_responder), review)
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:  # fmt: skip
                job_id = await _finished_job(ctx, client)
                # Reviewed against a packet: its key lives in app_review_packets, not the sheet.
                submission_id = (await JobStore(ctx).get(job_id)).submission_id
                packet = Packet(submission_id, "syn_venue", "pap7", None, FORM.read_text(),
                                now_iso())  # fmt: skip
                async with ctx.store.tx() as tx:
                    await PacketStore(ctx).insert(tx, packet)
                url = f"{PREFIX}/jobs/{job_id}/worksheet"
                await client.put(f"{url}/fields/expertise", json={"value": "2. Expert"})
                await client.put(
                    f"{url}/rulings/criterion:readiness",
                    json={"side": "higher", "note": "The workload holds.", "value": MERIT[2]},
                )
                sheet = (await client.get(url)).json()
                assert sheet["rulings"], "the parity check needs a ruling to compare"
                assert sheet["packet_key"] == "pap7"
                job = (await client.get(f"{PREFIX}/jobs/{job_id}")).json()
                # The job page names the program and offers its form from the job alone.
                assert (job["program_name"], job["has_form"]) == ("Synthetic venue", True)
                run_id = job["run_id"]
                run = (await client.get(f"/api/v1/runs/{run_id}")).json()
                state = (await client.get(f"/api/v1/runs/{run_id}/state")).json()

                got = await client.get(
                    f"{PREFIX}/queue/details", params=[("job_id", job_id), ("job_id", "job_gone")]
                )
                assert got.status_code == 200, got.text
                body = got.json()
                assert body["errors"] == {"job_gone": "no review job 'job_gone'"}
                detail = body["details"][job_id]
                assert detail["run"]["status"] == run["status"]
                assert detail["run"]["spec"]["criteria"] == run["spec"]["criteria"]
                seats = [p["participant_id"] for p in run["spec"]["participants"]]
                assert [p["participant_id"] for p in detail["run"]["spec"]["participants"]] == seats
                assert detail["state"]["stances"] == state["stances"]
                assert detail["state"]["cruxes"] == state["cruxes"]
                standing = detail["worksheet"]
                assert standing["status"] == sheet["status"]
                assert standing["missing"] == sheet["missing"]
                assert standing["fields"] == [
                    {k: f[k] for k in ("field_id", "required", "confirmed")}
                    for f in sheet["fields"]
                ]
                for key in ("packet_key", "rulings", "approval", "cruxes"):
                    assert standing[key] == sheet[key], key
                # The ruling set the rating in the same write.
                assert {f["field_id"] for f in standing["fields"] if f["confirmed"]} == {
                    "expertise", "overall_merit"
                }
                assert (await client.get(f"{PREFIX}/queue/details")).status_code == 422
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_queue_details_keep_the_jobs_whose_program_reads(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch, review_responder: Responder
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    review = ReviewApp()
    ctx = await _context(lineup_home, review_responder, review)
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    read = queue_details.program_for_run

    async def broken_other(ctx: KernelContext, spec: RunSpec) -> Any:
        program = await read(ctx, spec)
        if program.program_id == "syn_other":
            raise NotFound("no program 'syn_other'")
        return program

    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:  # fmt: skip
                good = await _finished_job(ctx, client)
                bad = await _finished_job(ctx, client, "syn_other")
                monkeypatch.setattr(queue_details, "program_for_run", broken_other)
                got = await client.get(
                    f"{PREFIX}/queue/details", params=[("job_id", good), ("job_id", bad)]
                )
                assert got.status_code == 200, got.text
                body = got.json()
                assert body["errors"] == {bad: "no program 'syn_other'"}
                assert list(body["details"]) == [good]
                assert body["details"][good]["worksheet"]["fields"]
    finally:
        await ctx.close()


def test_panel_median_and_spread_follow_the_scale_not_the_listing() -> None:
    best_first = ["1. Strong accept", "2. Accept", "3. Weak reject", "4. Reject"]
    field = FormField(field_id="merit", question="Merit", kind="choice", required=True,
                      source="criterion", ref="merit", options=best_first,
                      values=[4, 3, 2, 1])  # fmt: skip
    stances = {"a": 4, "b": 3, "c": 2, "d": 1}
    panel = panel_position(field, decided=None, stances=stances, ordered=True)
    # The lower median on the scale is 2, "Weak reject"; the spread is 3 scale units.
    assert panel.value == "3. Weak reject" and panel.spread == 3.0
    listed = field.model_copy(update={"options": best_first[::-1], "values": [1, 2, 3, 4]})
    same = panel_position(listed, decided=None, stances=stances, ordered=True)
    assert (same.value, same.spread) == (panel.value, panel.spread)


def test_a_send_back_carries_the_reviewers_ratings_and_rulings() -> None:
    """A rewrite request keeps the reviewer's judgment: their ratings and their rulings go
    to the writer with the request, and the instructions forbid inventing reasons."""
    from types import SimpleNamespace

    from apps.review.programs import FormField, ReviewForm
    from apps.review.worksheet.model import FieldState, Ruling, StoredWorksheet
    from apps.review.worksheet.revise import _REWRITE, reviewer_context

    form = ReviewForm(format="linklings", fields=[
        FormField(field_id="merit", question="Overall Merit", kind="choice", required=True,
                  options=["1. ACCEPT", "2. REJECT"], source="criterion", ref="m",
                  values=[2, 1]),
        FormField(field_id="weak", question="Weaknesses", kind="text", required=True,
                  source="section", ref="weak"),
    ])  # fmt: skip
    sheet = StoredWorksheet(
        states={"merit": FieldState(value="2. REJECT"), "weak": FieldState(value="text")},
        rulings={"claim:e7": Ruling(side="falls", note="Table 2 has five runs", at="t")},
    )
    events = {"e7": SimpleNamespace(text="The runs are not repeated.")}
    context = reviewer_context(form, sheet, events)
    assert "Rating, Overall Merit: 2. REJECT" in context
    assert 'the claim "The runs are not repeated."' in context
    assert "ruled that it does not hold (Table 2 has five runs)" in context
    assert reviewer_context(form, StoredWorksheet(), events) == ""
    assert "do not invent them" in _REWRITE and "stay as they are" in _REWRITE
