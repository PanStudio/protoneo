"""Report revisions are numbered per (run, template) and never overwritten."""

from __future__ import annotations

from protoneo.store import Store


async def test_revisions_increment_and_latest_wins(store: Store, run_id: str) -> None:
    async with store.tx() as tx:
        first = await store.reports.insert_revision(
            tx, run_id=run_id, template_id="t", status="complete", body="{}", structured={"x": 1}
        )
        second = await store.reports.insert_revision(
            tx,
            run_id=run_id,
            template_id="t",
            status="complete",
            body="{}",
            structured={"x": 2},
            protected_fields=["x"],
            edited_by="human",
        )
    assert (first.revision, second.revision) == (1, 2)
    latest = await store.reports.latest(run_id, "t")
    assert latest is not None and latest.structured == {"x": 2}
    assert latest.protected_fields == ["x"]
    assert [r.revision for r in await store.reports.revisions(run_id, "t")] == [1, 2]


async def test_latest_for_runs_reads_only_the_structured_keys_asked_for(
    store: Store, run_id: str
) -> None:
    structured = {"decisions": [{"id": "a", "score": 3}], "lists": ["long"] * 5, "note": "n"}
    async with store.tx() as tx:
        await store.reports.insert_revision(
            tx, run_id=run_id, template_id="t", status="complete", body="b", structured=structured
        )
    key = (run_id, "t")
    whole = (await store.reports.latest_for_runs([run_id]))[key]
    picked = (
        await store.reports.latest_for_runs([run_id], structured_keys=["decisions", "note", "gone"])
    )[key]
    none = (await store.reports.latest_for_runs([run_id], structured_keys=[]))[key]
    assert whole.structured == structured and none.structured == {}
    assert picked.structured == {"decisions": structured["decisions"], "note": "n", "gone": None}
    assert (picked.status, picked.revision, picked.body) == ("complete", 1, "")
