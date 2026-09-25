"""The ProtoNeo error hierarchy.

Every kernel error derives from ``ProtoNeoError`` and carries a stable
``type_uri``, a ``title`` and an HTTP ``status`` so the API can render it as
RFC 9457 problem+json without a lookup table. Type URIs never change once
published; add a new class instead of renaming one.
"""

from __future__ import annotations

from typing import Any, ClassVar

__all__ = [
    "ConfidentialityViolation",
    "Conflict",
    "ContextBudgetExceeded",
    "ContractViolation",
    "GatewayUnavailable",
    "LoginFailed",
    "LoginRequired",
    "NotFound",
    "ProtoNeoError",
    "ValidationFailed",
]

_URI = "urn:protoneo:error:"


class ProtoNeoError(Exception):
    """Base class for all kernel errors."""

    type_uri: ClassVar[str] = _URI + "internal"
    title: ClassVar[str] = "Internal error"
    status: ClassVar[int] = 500

    def __init__(self, detail: str = "", **extra: Any) -> None:
        super().__init__(detail or self.title)
        self.detail = detail or self.title
        self.extra = extra

    def to_problem(self, instance: str | None = None) -> dict[str, Any]:
        """The RFC 9457 problem+json body for this error."""
        body: dict[str, Any] = {
            "type": self.type_uri,
            "title": self.title,
            "status": self.status,
            "detail": self.detail,
        }
        if instance is not None:
            body["instance"] = instance
        body.update(self.extra)
        return body


class NotFound(ProtoNeoError):
    type_uri = _URI + "not-found"
    title = "Not found"
    status = 404


class Conflict(ProtoNeoError):
    type_uri = _URI + "conflict"
    title = "Conflict"
    status = 409


class ValidationFailed(ProtoNeoError):
    """Input failed validation. ``errors`` lists each problem."""

    type_uri = _URI + "validation-failed"
    title = "Validation failed"
    status = 422

    def __init__(
        self, detail: str = "", errors: list[str] | None = None, **extra: Any
    ) -> None:
        self.errors = list(errors or [])
        super().__init__(detail or "; ".join(self.errors), errors=self.errors, **extra)


class ContextBudgetExceeded(ProtoNeoError):
    """A source does not fit the model context in any source mode (rule 10)."""

    type_uri = _URI + "context-budget-exceeded"
    title = "Context budget exceeded"
    status = 422


class ConfidentialityViolation(ProtoNeoError):
    """A confidential run would reach a cloud model or a network tool (I-11)."""

    type_uri = _URI + "confidentiality-violation"
    title = "Confidentiality violation"
    status = 403


class ContractViolation(ProtoNeoError):
    """Turn output broke its output contract. ``messages`` feed the retry prompt."""

    type_uri = _URI + "contract-violation"
    title = "Contract violation"
    status = 422

    def __init__(self, messages: list[str], **extra: Any) -> None:
        self.messages = list(messages)
        super().__init__("; ".join(self.messages), messages=self.messages, **extra)


class LoginRequired(ProtoNeoError):
    """A model route needs a subscription login that is missing or no longer valid."""

    type_uri = _URI + "login-required"
    title = "Login required"
    status = 409


class LoginFailed(ProtoNeoError):
    """A subscription login flow could not be completed."""

    type_uri = _URI + "login-failed"
    title = "Login failed"
    status = 400


class GatewayUnavailable(ProtoNeoError):
    """The server started without a usable model gateway."""

    type_uri = _URI + "gateway-unavailable"
    title = "Gateway unavailable"
    status = 503
