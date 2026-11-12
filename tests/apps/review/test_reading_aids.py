"""A saved analysis cannot promote unmatched quotes or inferred support into facts."""

from apps.review.analysis.aids import build_claim_map
from apps.review.analysis.models import AnalysisCitation, AnalysisEdge, AnalysisNode
from apps.review.analysis.store import empty_analysis
from protoneo.core.spec import Locator, Span


def test_claim_map_rechecks_quotes_numbers_and_edge_direction() -> None:
    source = Span(
        source_id="src",
        span_id="src:00001",
        seq=1,
        kind="paragraph",
        text="The system does not reduce latency by 100 ms.",
        locator=Locator(),
    )
    quoted = AnalysisCitation(
        span_id=source.span_id,
        quote="The system reduces latency by 200 ms.",
        verification="verified",
    )
    claim = AnalysisNode(
        node_id="c",
        type="claim",
        label="Latency falls by 200 ms",
        detail="",
        citations=[quoted],
        verified=True,
        page=None,
        section=None,
    )
    result = AnalysisNode(
        node_id="r",
        type="result",
        label=source.text,
        detail="",
        citations=[quoted.model_copy(update={"quote": source.text})],
        verified=True,
        page=None,
        section=None,
    )
    analysis = empty_analysis("src").model_copy(
        update={
            "nodes": [claim, result],
            "edges": [AnalysisEdge(source="r", target="c", type="supports")],
        }
    )
    found = build_claim_map(analysis, [source]).claims[0]
    assert found.claim.verification == "unverified"
    assert found.claim.unsupported_numbers == ["200 ms"]
    assert found.evidence[0].node.verification == "verified"
    assert found.evidence[0].verification == "unverified"
    assert found.evidence[0].node.interpretation == "unverified"
