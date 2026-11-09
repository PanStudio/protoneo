"""Stable HTTP errors raised by the Write app."""

from __future__ import annotations

from protoneo.sdk import Conflict, ValidationFailed


class AgentUnavailable(ValidationFailed):
    type_uri = "urn:protoneo:error:write-agent-unavailable"
    title = "Coding agent unavailable"
    status = 503


class StaleManuscript(Conflict):
    type_uri = "urn:protoneo:error:write-stale-manuscript"
    title = "Manuscript changed since preview"
