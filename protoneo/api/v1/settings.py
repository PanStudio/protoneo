"""``GET`` and ``PUT /api/v1/settings`` over the ``protoneo.llm.settings`` store (§17, §19).

Secrets never leave the server: any string under a key that names a key,
secret, token, password or credential is replaced by ``MASK`` in responses,
and a ``PUT`` that echoes ``MASK`` back leaves the stored value unchanged.

``POST /settings/vlm/test`` asks the vision endpoint that source ingestion
hands to Docling (``vlm_endpoint``) to describe a small synthetic chart.
"""

from __future__ import annotations

import base64
import io
import re
import time
from typing import Any

import httpx
from fastapi import APIRouter
from pydantic import BaseModel, ValidationError

from protoneo.core.errors import ValidationFailed
from protoneo.llm import settings as llm_settings
from protoneo.llm.errors import sanitize_error_message
from protoneo.llm.model_identity import served_model_matches

__all__ = [
    "MASK", "VlmTest", "VlmTestResult", "mask_secrets", "restore_masked", "settings_router",
]  # fmt: skip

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


VLM_TEST_TIMEOUT_S = 120.0


class VlmTest(BaseModel):
    """Overrides for the stored ``vlm_endpoint``, so the UI can test before saving."""

    url: str | None = None
    model: str | None = None
    prompt: str | None = None


class VlmTestResult(BaseModel):
    ok: bool
    model: str
    description: str
    error: str
    seconds: float


def _chart_data_url() -> str:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (320, 200), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((60, 120, 120, 180), fill="#4472c4")
    draw.rectangle((180, 60, 240, 180), fill="#ed7d31")
    draw.text((75, 100), "20", fill="black")
    draw.text((195, 40), "40", fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def _vlm_config(body: VlmTest) -> dict[str, Any]:
    config: dict[str, Any] = llm_settings.load_settings().vlm_endpoint.model_dump()
    config.update({k: v.strip() for k, v in body.model_dump().items() if v and v.strip()})
    if not config["url"] or not config["model"]:
        raise ValidationFailed("enter the vision endpoint URL and model first")
    return config


async def _describe(config: dict[str, Any], transport: httpx.AsyncBaseTransport | None) -> str:
    url = str(config["url"]).rstrip("/")
    url = url if url.endswith("/chat/completions") else url + "/chat/completions"
    payload = {
        "model": config["model"], "temperature": config.get("temperature", 0.1),
        "top_p": config.get("top_p", 0.9),
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": config.get("prompt") or "Describe this figure."},
            {"type": "image_url", "image_url": {"url": _chart_data_url()}},
        ]}],
    }  # fmt: skip
    timeout = min(float(config.get("timeout") or VLM_TEST_TIMEOUT_S), VLM_TEST_TIMEOUT_S)
    async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
        response = await client.post(url, json=payload)
    response.raise_for_status()
    body = response.json()
    if not served_model_matches(config["model"], body.get("model")):
        raise ValueError(f"the endpoint served {body.get('model')!r}, not {config['model']!r}")
    return str(body["choices"][0]["message"]["content"] or "").strip()


def settings_router(transport: httpx.AsyncBaseTransport | None = None) -> APIRouter:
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

    @router.post("/settings/vlm/test")
    async def test_vlm(body: VlmTest) -> VlmTestResult:
        """Describe a synthetic chart with the vision endpoint. Failures come back as ``error``."""
        config = _vlm_config(body)
        started = time.monotonic()
        description, error = "", ""
        try:
            description = await _describe(config, transport)
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            error = sanitize_error_message(f"{type(exc).__name__}: {exc}")
        return VlmTestResult(
            ok=bool(description) and not error, model=config["model"], description=description,
            error=error, seconds=round(time.monotonic() - started, 1),
        )  # fmt: skip

    return router
