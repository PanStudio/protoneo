"""Core: the pure vocabulary every kernel layer shares.

This package holds identifiers (ULID-based), the injectable UTC clock, canonical
JSON and hashing, the error hierarchy with problem+json type URIs, durable event
type names, and the shared data types (RunSpec, ParticipantSpec, ProtocolSpec,
Budget, Criterion, Scale, Citation, Span, SourceSummary). It performs no IO and
depends on nothing else in the kernel. Nothing is re-exported here; import from
the submodules, for example ``protoneo.core.spec``.
"""
