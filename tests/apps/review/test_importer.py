"""Program import (S3.02): the CFP by rule, the review form with a scripted mapping, the
citation check on the mapping, and the draft gate on launch."""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from apps.review.manifest import ReviewApp
from apps.review.orchestrate import build_spec
from apps.review.policy import ReviewPolicy
from apps.review.programs.cfp import extract_venue, html_to_text
from apps.review.programs.models import Program
from apps.review.programs.store import ProgramStore
from protoneo.api.factory import create_app
from protoneo.llm.testing import Rule, ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import KernelContext, build_context

PREFIX = "/api/v1/apps/review"

CFP_HTML = """<html><body>
<h1>SynthConf 2031 Call for Papers</h1>
<p>Topics of interest include the following tracks:</p>
<p><strong>Storage:</strong><br>Parallel file systems and object stores.</p>
<p><strong>Scheduling:</strong><br>Batch and stream schedulers.</p>
<h3>Submission guidelines</h3>
<ul><li>Papers may not exceed eight (8) pages, excluding references.</li>
<li>Every reference must include a DOI or a link.</li></ul>
<p>Reviewing is double-blind.</p>
<p>Reviewers judge submissions on these aspects:</p>
<ol><li><em>Motivation.</em> State the problem.</li><li><em>Method.</em> Justify it.</li></ol>
</body></html>"""

FORM_BLOCK = """<<NEW REVIEW>>

<< submission reviewed: (p1) Some Paper >>

<< reviewer: Synthetic Reviewer (r@example.org) >>

<<REVIEW QUESTIONS>>


<< Strengths (required)
Strengths  List what the paper does well. >>






<< AI Use
AI Use  Say whether you used AI tools to write this review. >>






//GUIDANCE



<< Merit (required) >>


//1. ACCEPT: sound

//2. MAYBE: fixable

//3. REJECT: flawed



<< Expertise (required) >>


//1. Low

//2. High



<< Artifact (required) >>


//No (no measurements)

//Yes (reports measurements)



<< Email me a copy? >>


//yes


<< Thank you for reviewing! >>


//------------------------------------------------------------------------------
"""
# Linklings prints the scale guidance of every choice question as one comment line.
GUIDANCE = (
    "Merit. Rate the paper. 1. ACCEPT: sound. 2. MAYBE: fixable. 3. REJECT: flawed. "
    "Expertise. Your familiarity. Artifact. Whether the paper reports measurements."
)
FORM_BLOCK = FORM_BLOCK.replace("GUIDANCE", GUIDANCE)
FORM = "Instructions header.\n\n" + FORM_BLOCK + FORM_BLOCK.replace("(p1) Some", "(p2) Other")


def _seq_of(req: LLMRequest, phrase: str) -> str:
    text = "\n".join(m.content for m in req.messages)
    for seq, body in re.findall(r"⟦s:(\d+)⟧ (.+)", text):
        if phrase in body:
            return f"s:{seq}"
    raise AssertionError(f"no span holds {phrase!r}")


def _mapping(req: LLMRequest, merit_quote: str) -> dict[str, Any]:
    span = _seq_of(req, "Rate the paper")
    return {
        "strengths": {"answered_by": "panel"},
        "ai_use": {"answered_by": "human"},
        "merit": {"answered_by": "panel", "description": "Overall merit.",
                  "better": "lower_numbers",
                  "citations": [{"span": span, "quote": merit_quote}]},
        "expertise": {"answered_by": "human", "description": "", "citations": [],
                      "better": "higher_numbers"},
        "artifact": {"answered_by": "panel", "description": "Whether it reports measurements.",
                     "citations": [{"span": span, "quote": "Whether the paper reports"}]},
    }  # fmt: skip


@pytest.fixture
def llm() -> ScriptedLLM:
    # The first answer quotes words the form does not contain; the import must retry.
    return ScriptedLLM([
        Rule(tags={"kind": "program_import"}, times=1,
             content=lambda r: json.dumps(_mapping(r, "Rate the paper on novelty"))),
        Rule(tags={"kind": "program_import"},
             content=lambda r: json.dumps(_mapping(r, "Rate the paper."))),
    ])  # fmt: skip


@pytest.fixture
async def kernel(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch, llm: ScriptedLLM
) -> AsyncIterator[tuple[KernelContext, httpx.AsyncClient]]:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    ctx = await build_context(
        lineup_home, llm, manifests=[ReviewApp().manifest()], lineup="synthetic"
    )
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:  # fmt: skip
                yield ctx, client
    finally:
        await ctx.close()


def test_cfp_yields_page_limit_topics_and_aspects() -> None:
    venue = extract_venue(html_to_text(CFP_HTML))
    assert venue.name == "SynthConf 2031"
    assert (venue.page_limit, venue.references_count_toward_limit) == (8, False)
    assert venue.double_blind
    assert [t.split(":")[0] for t in venue.topics] == ["Storage", "Scheduling"]
    assert venue.assessment_aspects == ["Motivation. State the problem.", "Method. Justify it."]
    assert "Every reference must include a DOI or a link." in venue.submission_rules
    assert (venue.references_need_link, venue.references_need_all_authors) == (True, False)


async def test_form_import_is_a_cited_draft_that_launch_refuses(
    kernel: tuple[KernelContext, httpx.AsyncClient], llm: ScriptedLLM
) -> None:
    ctx, client = kernel
    body = {"program_id": "synth31", "form_text": FORM, "cfp_text": html_to_text(CFP_HTML)}
    made = await client.post(f"{PREFIX}/programs/import", json=body)
    assert made.status_code == 201, made.text
    assert llm.count(kind="program_import") == 2
    program = await ProgramStore(ctx).get("synth31")
    assert program.status == "draft"

    merit, artifact = program.criteria
    # The form lists its best option first; the scale runs worst to best all the same.
    assert merit.scale.labels == ["3. REJECT: flawed", "2. MAYBE: fixable", "1. ACCEPT: sound"]
    assert (merit.scale.min, merit.scale.max, merit.decision_rule) == (1, 3, "median")
    assert (artifact.scale.kind, artifact.decision_rule) == ("boolean", "majority")
    assert artifact.scale.labels == ["No (no measurements)", "Yes (reports measurements)"]
    legacy = program.model_dump(mode="json")
    legacy["criteria"][1]["scale"]["labels"] = []
    assert Program.model_validate(legacy).criteria[1].scale.labels == artifact.scale.labels
    assert program.review_form is not None
    fields = {f.field_id: f for f in program.review_form.fields}
    assert list(fields) == [
        "strengths", "ai_use", "merit", "expertise", "artifact", "email_me_a_copy"
    ]  # fmt: skip
    assert (fields["strengths"].source, fields["strengths"].ref) == ("section", "strengths")
    assert (fields["ai_use"].source, fields["ai_use"].ref) == ("human", None)
    assert fields["merit"].values == [3, 2, 1]
    assert fields["merit"].options[fields["merit"].values.index(3)] == "1. ACCEPT: sound"
    assert fields["strengths"].instructions == "Strengths  List what the paper does well."
    assert (fields["expertise"].source, fields["email_me_a_copy"].kind) == ("human", "confirm")
    assert fields["artifact"].values == [False, True]
    assert program.origin is not None
    assert [c.quote for c in program.origin.evidence["merit"]] == ["Rate the paper."]
    assert program.venue is not None and program.venue.page_limit == 8

    source = await ctx.sources.ingest_text("# Paper\n\nA claim.", title="paper")
    job = {"source_ids": [source.source_id], "program_id": "synth31", "role": "author"}
    assert (await client.post(f"{PREFIX}/jobs", json=job)).status_code == 409
    edited = {**program.model_dump(mode="json"), "status": "confirmed"}
    assert (await client.put(f"{PREFIX}/programs/synth31", json=edited)).json()["status"] == "draft"

    confirmed = await client.post(f"{PREFIX}/programs/synth31/confirm")
    assert confirmed.json()["status"] == "confirmed"
    spec = await build_spec(
        ctx, [source.source_id], program=await ProgramStore(ctx).get("synth31"), seed=0
    )
    rules = ReviewPolicy().system_rules(spec.participants[0], spec)
    assert "Motivation. State the problem." in rules and "Scheduling:" in rules
