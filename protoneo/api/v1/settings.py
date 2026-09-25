"""``GET`` and ``PUT /api/v1/settings`` over the ``protoneo.llm.settings`` store (§17, §19).

Secrets never leave the server: any string under a key that names a key,
secret, token, password or credential is replaced by ``MASK`` in responses,
and a ``PUT`` that echoes ``MASK`` back leaves the stored value unchanged.
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter
from pydantic import ValidationError

from protoneo.core.errors import ValidationFailed
from protoneo.llm import settings as llm_settings

__all__ = ["MASK", "mask_secrets", "restore_masked", "settings_router"]

MASK = "********"
_SECRET = re.compile(r"(api_?key|secret|token|password|credential)", re.IGNORECASE)


def mask_secrets(value: Any, *, key: str = "") -> Any:
    """``value`` with every non-empty secret string replaced by ``MASK``."""
    if isinstance(value, dict):
        return {k: mask_secrets(v, key=str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_secrets(v, key=key) for v in value]
    if isinstance(value, str) and value and _SECRET.search(key):
        return MASK
    return value


def restore_masked(value: Any, current: Any) -> Any:
    """``value`` with each ``MASK`` replaced by the stored value at the same place.

    The settings merge replaces nested objects whole, so an echoed mask must
    carry the stored secret back instead of being dropped. A mask with no
    stored value behind it is dropped.
    """
    if isinstance(value, dict):
        base = current if isinstance(current, dict) else {}
        return {
            k: restore_masked(v, base.get(k)) for k, v in value.items() if v != MASK or k in base
        }
    if isinstance(value, list):
        prior = current if isinstance(current, list) else []
        return [
            restore_masked(v, prior[i] if i < len(prior) else None) for i, v in enumerate(value)
        ]
    return current if value == MASK else value


def settings_router() -> APIRouter:
    router = APIRouter(tags=["settings"])

    @router.get("/settings")
    async def get_settings() -> dict[str, Any]:
        """Provider endpoints, model selections and parsing options, secrets masked."""
        current: dict[str, Any] = llm_settings.load_settings().model_dump()
        masked: dict[str, Any] = mask_secrets(current)
        return masked

    @router.put("/settings")
    async def put_settings(body: dict[str, Any]) -> dict[str, Any]:
        """Merge a partial update, save it and return the result, secrets masked."""
        try:
            stored = llm_settings.load_settings().model_dump()
            updated = llm_settings.update_settings(restore_masked(body, stored))
        except ValidationError as exc:
            errors = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
            raise ValidationFailed(errors=errors) from exc
        except ValueError as exc:
            raise ValidationFailed(str(exc)) from exc
        masked: dict[str, Any] = mask_secrets(updated.model_dump())
        return masked

    return router
