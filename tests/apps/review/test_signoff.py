"""The verify-yourself list: only what the panel could not check, each tied to its place."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from apps.review.programs import FormField
from apps.review.worksheet.document import document_stem, review_markdown
from apps.review.worksheet.model import (
    Approval,
    CitationView,
    FieldState,
    FieldView,
    Ruling,
    StoredWorksheet,
)
from apps.review.worksheet.signoff import (
    counts,
    digest,
    export_current,
    export_digest,
    signed_as_it_stands,
    verify_items,
)
from apps.review.worksheet.store import _sheet


def _span(span_id: str, text: str, *path: str) -> Any:
    where = SimpleNamespace(section_path=list(path))
    return SimpleNamespace(span_id=span_id, text=text, locator=where)


def test_lists_what_the_panel_could_not_check() -> None:
    cites = {
        "strengths": [
            CitationView(span_id="s:1", quote="we scale to 4096 nodes", verification="verified"),
            CitationView(span_id="s:2", quote="latency falls 40%", verification="unverified",
                         event_id="e7"),
        ],
        "weaknesses": [CitationView(span_id="s:2", quote="latency falls 40%",
                                    verification="unverified", event_id="e7")],
    }  # fmt: skip
    events = {"e7": SimpleNamespace(text="Latency falls 40% at 64 nodes.",
                                    ext={"unsupported_numbers": ["40%"]})}  # fmt: skip
    spans = [
        _span("s:3", "Our code is available at https://github.com/acme/kestrel."),
        _span("s:4", "Theorem 2. The schedule is optimal."),
        _span("s:5", "Theorem 2 holds under load."),
        _span("s:9", "See https://github.com/other/tool.", "References"),
    ]
    answers = {"weaknesses": "The design is clear. Prior work already showed this result."}
    items = verify_items(citations=cites, answers=answers, events=events, spans=spans)
    by_kind = {i.kind: i for i in items}
    assert [i.kind for i in items] == ["quote", "numbers", "external", "artifact", "proof"]
    # A quote two answers rest on is one item naming both; a verified quote is not listed.
    assert by_kind["quote"].field_ids == ["strengths", "weaknesses"]
    assert by_kind["numbers"].detail.startswith("40%")
    assert by_kind["external"].detail == "Prior work already showed this result."
    # The paper's own artifact, not one its references point to; each theorem once.
    assert by_kind["artifact"].detail == "https://github.com/acme/kestrel"
    assert by_kind["proof"].title == "The proof of Theorem 2"


def test_an_artifact_split_by_a_line_break_reads_whole_and_once() -> None:
    def artifacts(*texts: str) -> list[str]:
        spans = [_span(f"s:{n}", t) for n, t in enumerate(texts)]
        items = verify_items(citations={}, answers={}, events={}, spans=spans)
        return [i.detail for i in items]

    # The intro's copy of the abstract's URL, split across two lines: one item, whole.
    assert artifacts(
        "Tanager is available at https://github.com/uber/ tanager .",
        "Tanager is available at https://github.com/uber/tanager .",
    ) == ["https://github.com/uber/tanager"]
    # A slash the sentence goes on past is where the URL ends.
    assert artifacts("Mirrored at https://gitlab.com/acme/ under the same license.") == [
        "https://gitlab.com/acme/"
    ]
    # Cut short where the tail can't be told from prose, it yields to the whole URL;
    # a sibling path is another artifact.
    assert artifacts(
        "See https://github.com/uber/ tanager for the code.",
        "It lives at https://github.com/uber/tanager.",
        "Docs at https://github.com/uber/tanager-docs.",
    ) == ["https://github.com/uber/tanager", "https://github.com/uber/tanager-docs"]


def test_a_claim_about_other_work_is_one_list_item_not_the_next() -> None:
    answers = {"strengths": "- It fills a gap prior work leaves open.\n- Building on it is easy."}
    items = verify_items(citations={}, answers=answers, events={}, spans=[])
    assert [i.detail for i in items] == ["It fills a gap prior work leaves open."]


def test_an_empty_review_has_nothing_to_verify() -> None:
    assert verify_items(citations={}, answers={}, events={}, spans=[]) == []


def test_counts_say_how_each_answer_became_yours() -> None:
    fields = [
        *(FormField(field_id=x, question=x, kind="text", required=True, source="section", ref=x)
          for x in "ab"),
        FormField(field_id="c", question="C", kind="text", required=False, source="human"),
        FormField(field_id="d", question="D", kind="choice", required=True, source="human",
                  options=["1", "2"]),
    ]  # fmt: skip
    states = {
        "a": FieldState(value="draft", origin="panel"),
        "b": FieldState(value="mine", origin="you"),
        "c": FieldState(value="own words", origin="you"),
        "d": FieldState(value="2", origin="you"),
    }
    rulings = {"claim:e3": Ruling(side="falls", at="t")}
    out = counts(fields, states, {"a": "draft", "b": "draft"}, rulings, [], {})
    assert out == {"accepted": 1, "edited": 1, "written": 1, "rated": 1, "ruled": 1,
                   "checked": 0, "unchecked": 0}  # fmt: skip
    assert digest(states, rulings) != digest(states, {})


def test_a_tick_changed_after_signing_asks_again_but_an_older_signature_holds() -> None:
    states = {"a": FieldState(value="mine", origin="you")}
    signed = Approval(at="t", digest=digest(states, {}, ["proof:s1"]))
    assert signed_as_it_stands(signed, states, {}, ["proof:s1"])
    assert not signed_as_it_stands(signed, states, {}, [])
    # Signed before ticks were covered: held to its answers and rulings alone.
    older = Approval(at="t", digest=digest(states, {}))
    assert signed_as_it_stands(older, states, {}, [])
    assert not signed_as_it_stands(older, {"a": FieldState(value="new", origin="you")}, {}, [])


def test_the_review_files_share_the_signed_review_name() -> None:
    # The signed review (named in the browser) and these files read as one set.
    title = "Tanager: fast and easy distributed deep learning in TensorFlow"
    assert document_stem(title, "job_1") == (
        "tanager-fast-and-easy-distributed-deep-learning-in-your-review"
    )
    assert document_stem("A short title", "job_1") == "a-short-title-your-review"
    assert document_stem("???", "job_1") == "job_1-your-review"


def test_a_signed_review_says_an_open_optional_question_was_left_not_pending() -> None:
    def field(fid: str, origin: Any, confirmed: bool, value: Any = None) -> FieldView:
        return FieldView(
            field_id=fid, question=fid.title(), instructions="", kind="text", required=False,
            options=[], value=value, origin=origin, confirmed=confirmed, panel_value=None,
            panel_spread=None, panel_label=None, citations=[], suggestion=None,
        )  # fmt: skip

    fields = [field("strengths", "you", True, "Clear."), field("comments", "panel", False),
              field("copy", None, False)]  # fmt: skip
    signed = review_markdown("T", fields, when="2026-11-14", signed="2026-11-14 02:20",
                             current=True)  # fmt: skip
    assert "Clear." in signed and signed.count("_Left unanswered._") == 2
    assert "yet" not in signed
    draft = review_markdown("T", fields, when="2026-11-14")
    assert "_Not yours yet:" in draft and "_Not answered yet._" in draft


def test_an_export_holds_while_answers_and_ruling_notes_stand() -> None:
    states = {"merit": FieldState(value="3", origin="you")}
    rulings = {"criterion:merit": Ruling(side="higher", note="The workload holds.", at="t")}
    sheet = StoredWorksheet(states=states, rulings=rulings, exported_at="t",
                            exported_digest=export_digest(states, rulings))  # fmt: skip
    assert export_current(sheet)
    renoted = {"criterion:merit": rulings["criterion:merit"].model_copy(update={"note": "No."})}
    assert not export_current(sheet.model_copy(update={"rulings": renoted}))
    # A worksheet exported before exports kept a digest loads as exported as it stands.
    stored = {"states": {k: v.model_dump() for k, v in states.items()}, "packet_key": "syn001"}
    row = {"status": "exported", "exported_at": "t", "fields": json.dumps(stored)}
    legacy = _sheet(row)
    assert export_current(legacy) and legacy.rulings == {} and legacy.approval is None
    assert not export_current(_sheet({**row, "status": "ready"}))


def test_an_unresolved_audit_finding_shows_only_while_its_text_stands() -> None:
    from types import SimpleNamespace

    from apps.review.worksheet.signoff import verify_items

    finding = SimpleNamespace(
        review_excerpt="The baseline must add RDMA.", type="disproportionate", span="",
        source_quote="", explanation="An optional extension made a condition.",
    )  # fmt: skip
    draft = {"weak": "The design is sound. The baseline must add RDMA."}
    [item] = [i for i in verify_items(citations={}, answers=draft, events={}, spans=[],
                                      audit=[finding]) if i.kind == "audit"]  # fmt: skip
    assert item.field_ids == ["weak"] and "disproportionate" in item.detail
    edited = {"weak": "The design is sound. An RDMA baseline would be optional."}
    items = verify_items(citations={}, answers=edited, events={}, spans=[], audit=[finding])
    assert not [i for i in items if i.kind == "audit"]
