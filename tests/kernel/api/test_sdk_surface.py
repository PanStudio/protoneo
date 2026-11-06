"""§15.1: protoneo.sdk exports the implemented public surface and nothing unplanned."""

from __future__ import annotations

import protoneo.sdk as sdk

# Architecture §15.1, verbatim.
SPEC_NAMES = frozenset(
    """
    KernelContext AppManifest UIPlugin LLMCacheMode
    Policy OutputContract ContractViolation RenderedPrompt
    Protocol Step Stop TurnRequest TurnKind AgendaItem RunState ProtocolSpec
    RunSpec ParticipantSpec InferenceParams Criterion Scale Budget Confidentiality
    LedgerEventDraft LedgerEvent LedgerView LedgerState Citation Crux
    Source Span SourceInput SourceSummary
    Tool ToolSpec ToolResult ToolContext
    CastingPolicy CastingContext CastingPlan DiversityReport expertise_areas assign_models
    ReportTemplate SectionSpec FieldBinding Report
    Exporter ExportResult
    EnsembleSpec EnsembleResult CriterionAggregate
    EvalDataset EvalCase EvalScorer EvalConfig
    NotFound Conflict ValidationFailed ContextBudgetExceeded ConfidentialityViolation
    ProtoNeoError
    """.split()
)

# §15.1 names whose kernel type does not exist yet. A slice that adds one moves it
# into the SDK and deletes it here.
NOT_YET = frozenset(
    """
    Source SourceInput
    CastingPolicy CastingContext CastingPlan DiversityReport expertise_areas assign_models
    EvalDataset EvalCase EvalScorer EvalConfig
    """.split()
)

# Exported beyond the §15.1 list because apps already use them.
EXTRAS = frozenset(
    """
    Capability DecisionRule EventRow GenericPolicy IngestOptions Lineup ModelBinding
    ReportSection RunMetrics RunRecord ScaleValue TurnRow build_context now_iso open_kernel
    render_metrics_markdown strip_markers
    ChatMessage JsonSchemaFormat LLMRequest LLMResult served_model_matches verify_quote
    BuiltinTool SpanLookup check_context_budget render_retry render_source span_marker
    vision_options
    """.split()
)


def test_sdk_exports_exactly_the_implemented_names() -> None:
    assert NOT_YET <= SPEC_NAMES
    assert set(sdk.__all__) == (SPEC_NAMES - NOT_YET) | EXTRAS
    assert len(sdk.__all__) == len(set(sdk.__all__))
    for name in sdk.__all__:
        assert getattr(sdk, name) is not None, name
