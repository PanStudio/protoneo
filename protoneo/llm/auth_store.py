"""Subscription credentials on disk (architecture §17).

One JSON file per provider at ``$PROTONEO_HOME/auth/<provider>.json``, the
file mode 0600 inside a 0700 directory. Writes go to a temporary file that is
renamed over the old one, so a crash never leaves half a token. Nothing here
is ever returned by the API: ``AuthStatus`` carries only what the UI shows.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

__all__ = ["AuthStatus", "AuthStore", "Credentials", "jwt_claims"]

AUTH_DIR = "auth"


class Credentials(BaseModel):
    """OAuth tokens for one provider. ``expires_at`` is Unix seconds."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    provider: str
    access: str
    refresh: str
    expires_at: float
    account_id: str = ""
    email: str | None = None
    plan: str | None = None

    def expires_within(self, seconds: float, now: float | None = None) -> bool:
        return (now if now is not None else time.time()) + seconds >= self.expires_at


class AuthStatus(BaseModel):
    """What the UI may know about a login. No token, no account id."""

    provider: str
    display_name: str
    logged_in: bool
    account_email: str | None = None
    plan: str | None = None
    expires_at: str | None = None


def jwt_claims(token: str) -> dict[str, Any]:
    """The payload of a JWT without verifying it, or ``{}`` if it is not one.

    The claims only label the account for the UI and route requests; the
    token's validity is the provider's to judge.
    """
    parts = token.split(".")
    if len(parts) != 3:
        return {}
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        value = json.loads(base64.urlsafe_b64decode(payload))
    except (binascii.Error, ValueError, UnicodeDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


class AuthStore:
    """Reads and writes ``<home>/auth/<provider>.json``."""

    def __init__(self, home: Path) -> None:
        self.root = home / AUTH_DIR

    def path(self, provider: str) -> Path:
        return self.root / f"{provider}.json"

    def load(self, provider: str) -> Credentials | None:
        path = self.path(provider)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return Credentials.model_validate({**data, "provider": provider})
        except FileNotFoundError:
            return None
        except (OSError, ValueError, ValidationError):
            return None

    def save(self, creds: Credentials) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.root.chmod(0o700)
        path = self.path(creds.provider)
        tmp = path.with_suffix(".json.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(creds.model_dump(), fh, indent=2)
        tmp.chmod(0o600)
        os.replace(tmp, path)

    def delete(self, provider: str) -> bool:
        try:
            self.path(provider).unlink()
        except FileNotFoundError:
            return False
        return True

    def status(self, provider: str, display_name: str) -> AuthStatus:
        creds = self.load(provider)
        if creds is None:
            return AuthStatus(provider=provider, display_name=display_name, logged_in=False)
        expires = datetime.fromtimestamp(creds.expires_at, UTC).isoformat()
        return AuthStatus(
            provider=provider, display_name=display_name, logged_in=True,
            account_email=creds.email, plan=creds.plan, expires_at=expires,
        )  # fmt: skip
