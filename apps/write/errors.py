"""Stable HTTP errors raised by the Write app."""

from __future__ import annotations

from protoneo.sdk import ConfidentialityViolation, Conflict, ValidationFailed


class AgentUnavailable(ValidationFailed):
    type_uri = "urn:protoneo:error:write-agent-unavailable"
    title = "Coding agent unavailable"
    status = 503


class WriteCloudModel(ConfidentialityViolation):
    type_uri = "urn:protoneo:error:write-cloud-model"
    title = "Write model violates confidentiality"


class StaleManuscript(Conflict):
    type_uri = "urn:protoneo:error:write-stale-manuscript"
    title = "Manuscript changed since preview"
