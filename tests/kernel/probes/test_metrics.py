"""Deliberation metrics on hand-computed ledgers (architecture §10.3)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import pytest

from protoneo.core.scale import Scale, ScaleValue
from protoneo.core.spec import Citation, Criterion, ParticipantSpec, ProtocolSpec, RunSpec
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent
from protoneo.probes.metrics import TurnStat, compute_metrics, render_metrics_markdown
from protoneo.store import TurnRow

T0 = datetime(2026, 1, 1, tzinfo=UTC)
FIVE = Scale(kind="numeric", min=1, max=5, step=1)
PICK = Scale(kind="categorical", options=["x", "y"])


def ai(pid: str, model: str, role: str | None = None) -> ParticipantSpec:
    return ParticipantSpec(
        participant_id=pid, kind="ai", role=role or f"role {pid}", model=model,
        capabilities={"assess", "respond"},
    )  # fmt: skip


SPEC = RunSpec(
    app="test_app",
    criteria=[
        Criterion(criterion_id="q", title="Q", scale=FIVE),
        Criterion(criterion_id="k", title="K", scale=PICK, decision_rule="majority"),
    ],
    participants=[ai("a", "m1", "skeptic"), ai("b", "m2"), ai("c", "m3")],
    protocol=ProtocolSpec(name="independent"),
    policy="default",
)


class Ledger:
    def __init__(self) -> None:
        self.events: list[LedgerEvent] = []

    def add(self, kind: str, speaker: str, *targets: str, **kw: Any) -> str:
        seq = len(self.events) + 1
        kw.setdefault("verification", "not_applicable")
        self.events.append(LedgerEvent(
            run_id="r1", seq=seq, event_id=f"e{seq}", local_id=f"l{seq}", kind=kind,
            speaker=speaker, targets=list(targets), created_at=T0, **kw,
        ))  # fmt: skip
        return f"e{seq}"

    def stance(self, speaker: str, value: ScaleValue, *targets: str, crit: str = "q") -> str:
        return self.add("stance", speaker, *targets, criterion_id=crit, value=value)

    def claim(self, speaker: str, verification: str = "verified") -> str:
        cite = Citation(span_id="s1", quote="q", status="verified")
        return self.add("claim", speaker, verification=verification, citations=[cite])

    def metrics(self, turns: list[TurnStat] | None = None, **kw: Any) -> Any:
        return compute_metrics(reduce(self.events), turns or [], SPEC, **kw)


def test_herding_all_toward_is_plus_one() -> None:
    led = Ledger()
    led.stance("a", 1), led.stance("b", 5), led.stance("c", 5)
    basis = led.claim("b")
    led.stance("a", 3, basis)  # others mean 1.0: |0.5-1| < |0-1|
    led.stance("c", 4, basis)  # others a=0.5, b=1.0, mean 0.75: |0.75-0.75| < |1-0.75|
    m = led.metrics()
    assert m.herding_index == 1.0
    assert (m.herding.toward, m.herding.away, m.herding.neutral) == (2, 0, 0)
    assert m.herding_by_criterion["q"].index == 1.0
    assert m.dispersion["q"].initial == 1.0 and m.dispersion["q"].final == 0.5


def test_herding_all_away_is_minus_one() -> None:
    led = Ledger()
    led.stance("a", 2), led.stance("b", 4), led.stance("c", 4)
    led.stance("a", 1)  # others mean 0.75: |0-0.75| > |0.25-0.75|
    led.stance("c", 5)  # others a=0, b=0.75, mean 0.375: |1-0.375| > |0.75-0.375|
    assert led.metrics().herding_index == -1.0


def test_herding_mixed_uses_ledger_prefix_and_skips_categorical() -> None:
    led = Ledger()
    led.stance("a", 1), led.stance("b", 5), led.stance("c", 3)
    led.stance("a", 2)  # others mean 0.75: toward
    led.stance("c", 1)  # others a=0.25, b=1.0, mean 0.625: away
    led.stance("b", "x", crit="k"), led.stance("b", "y", crit="k")  # counted, not scored
    led.stance("a", 4)  # others c=0, b=1.0, mean 0.5: 0.25 to 0.75 is level, neutral
    m = led.metrics()
    assert m.herding_index == 0.0
    assert (m.herding.toward, m.herding.away, m.herding.neutral) == (1, 1, 1)
    assert m.changes == {"k": 1, "q": 3} and m.total_changes == 4
    assert "k" not in m.herding_by_criterion
    assert "k" not in m.dispersion


def test_herding_is_none_without_changes_and_zero_without_others() -> None:
    led = Ledger()
    led.stance("a", 1)
    assert led.metrics().herding_index is None
    led.stance("a", 5)
    m = led.metrics()
    assert m.herding_index == 0.0 and m.evidence_backed_change_ratio == 0.0


def test_evidence_backed_ratio_ignores_stance_only_and_untrusted_bases() -> None:
    led = Ledger()
    s_b = led.stance("b", 5)
    led.stance("a", 1), led.stance("c", 1)
    good = led.claim("b")
    weak = led.claim("c", verification="unverified")
    led.stance("a", 3, good, s_b)  # trusted claim: backed
    led.stance("c", 5, s_b)  # stance only: not backed
    led.stance("a", 2, weak)  # unverified claim with no backing yet: not backed
    led.add("evidence", "b", weak, verification="verified")  # weak is trusted from here on
    led.stance("c", 4, s_b)
    m = led.metrics()
    assert m.total_changes == 4
    assert m.evidence_backed_change_ratio == 0.25


def test_model_diversity_herfindahl_matches_hand_values() -> None:
    spec = SPEC.model_copy(update={"participants": [
        ai("a", "m1"), ai("b", "m2"), ai("c", "m3"), ai("d", "m4"),
        ParticipantSpec(participant_id="h", kind="human", role="chair", capabilities={"assess"}),
    ]})  # fmt: skip
    fam = {"m1": "llama", "m2": "llama", "m3": "qwen"}
    m = compute_metrics(reduce([]), [], spec, families=fam)
    div = m.model_diversity
    assert div.herfindahl == pytest.approx(0.5**2 + 0.25**2 + 0.25**2)  # 0.375
    assert div.families == ["llama", "other", "qwen"]
    assert div.by_participant == {"a": "llama", "b": "llama", "c": "qwen", "d": "other"}
    one = dict.fromkeys(["m1", "m2", "m3", "m4"], "f")
    same = compute_metrics(reduce([]), [], spec, families=one)
    assert same.model_diversity.herfindahl == 1.0


def test_citations_usage_and_markdown() -> None:
    led = Ledger()
    led.claim("a")
    bad = Citation(span_id="s2", quote="z", status="unverified")
    ref = Citation(event_id="e1", status="verified")
    led.add("claim", "b", verification="unverified", citations=[bad, ref])
    led.add("claim", "c", verification="uncited")
    row = TurnRow(
        run_id="r1", turn_id="t1", participant_id="a", kind="assess", phase="independent",
        round=0, created_at="x", model_served="m1", latency_ms=1500,
        usage={"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120,
               "cost_usd": 0.01, "junk": "x"},
    )  # fmt: skip
    turns = [TurnStat.from_row(row), TurnStat.from_row(row).model_copy(update={"phase": "p2"})]
    m = led.metrics(turns)
    assert m.citation_verification_rate == 0.5
    assert m.citations_by_participant["b"].total == 1
    assert (m.uncited_claim_count, m.unverified_claim_count) == (1, 1)
    assert m.usage.total.total_tokens == 240 and m.usage.total.turns == 2
    assert m.usage.by_participant["a"].wall_seconds == 3.0
    assert set(m.usage.by_phase) == {"independent", "p2"}
    json.dumps(m.model_dump(mode="json"))
    md = render_metrics_markdown(m, SPEC)
    assert "| skeptic | 2 | 200 |" in md and "Citation verification rate: 50%" in md
