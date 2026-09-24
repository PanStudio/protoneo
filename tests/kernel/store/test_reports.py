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
