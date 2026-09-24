"""Model discovery for ``LiteLLMGateway``.

A LiteLLM proxy reports each deployment at ``/v1/model/info`` with its
upstream ``api_base``, context window and capability flags. Other
OpenAI-compatible servers only list names at ``/v1/models``.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import httpx

from protoneo.llm.model_identity import classify_locality, model_family
from protoneo.llm.types import Locality, ModelCapability, ModelInfo, ModelTier

__all__ = ["fetch_model_info", "info_from_listing", "info_from_model_info", "overlay", "with_flags"]

logger = logging.getLogger("protoneo.llm.gateway_discovery")

_FLAG_CAPABILITIES: dict[str, ModelCapability] = {
    "supports_function_calling": ModelCapability.FUNCTION_CALLING,
    "supports_response_schema": ModelCapability.STRUCTURED_OUTPUT,
    "supports_vision": ModelCapability.VISION,
    "supports_reasoning": ModelCapability.EXTENDED_THINKING,
}
_MEASURED_FLAGS: dict[str, ModelCapability] = {
    "tool_calling": ModelCapability.FUNCTION_CALLING,
    "json_schema": ModelCapability.STRUCTURED_OUTPUT,
    "vision": ModelCapability.VISION,
}
_LOCALITY_RANK: dict[str, int] = {"local": 0, "lan": 1, "cloud": 2}


def _root(api_base: str) -> str:
    base = api_base.rstrip("/")
    return base[: -len("/v1")] if base.endswith("/v1") else base


def _info(
    model_id: str, locality: Locality, families: Mapping[str, str], **fields: Any
) -> ModelInfo:
    return ModelInfo(
        model_id=model_id,
        provider=model_id.split("/", 1)[0] if "/" in model_id else "gateway",
        litellm_model=f"openai/{model_id}",
        family=model_family(model_id, families),
        locality=locality,
        tier=ModelTier.CLOUD_API if locality == "cloud" else ModelTier.LOCAL,
        runtime_location=locality,
        **fields,
    )


def info_from_model_info(
    entry: Mapping[str, Any], families: Mapping[str, str] | None = None
) -> ModelInfo | None:
    """Build ``ModelInfo`` from one ``/v1/model/info`` deployment.

    A deployment without an ``api_base`` uses its provider's hosted endpoint,
    so it counts as ``cloud``.
    """
    name = entry.get("model_name")
    meta = entry.get("model_info") or {}
    if not isinstance(name, str) or not name or meta.get("mode") == "embedding":
        return None
    params = entry.get("litellm_params") or {}
    capabilities = {ModelCapability.STREAMING} | {
        cap for flag, cap in _FLAG_CAPABILITIES.items() if meta.get(flag)
    }
    context = meta.get("max_input_tokens") or meta.get("max_tokens") or 0
    return _info(
        name,
        classify_locality(params.get("api_base")),
        families or {},
        capabilities=capabilities,
        max_context=int(context) if isinstance(context, int) else 0,
        display_name=name,
    )


def info_from_listing(
    entry: Mapping[str, Any], api_base: str, families: Mapping[str, str] | None = None
) -> ModelInfo | None:
    """Build ``ModelInfo`` from a ``/v1/models`` entry, located at the endpoint host."""
    name = entry.get("id")
    if not isinstance(name, str) or not name:
        return None
    return _info(
        name,
        classify_locality(api_base),
        families or {},
        capabilities={ModelCapability.STREAMING},
        display_name=name,
    )


def _merge(found: dict[str, ModelInfo], info: ModelInfo) -> None:
    """Keep the first deployment of a name but the least private locality of all."""
    first = found.get(info.model_id)
    if first is None:
        found[info.model_id] = info
    elif _LOCALITY_RANK[info.locality] > _LOCALITY_RANK[first.locality]:
        found[info.model_id] = first.model_copy(
            update={"locality": info.locality, "tier": info.tier}
        )


async def fetch_model_info(
    api_base: str, api_key: str, *, family_overrides: Mapping[str, str] | None = None
) -> dict[str, ModelInfo]:
    """Read ``/v1/model/info``, falling back to ``/v1/models``."""
    headers = {"Authorization": f"Bearer {api_key}"}
    found: dict[str, ModelInfo] = {}
    async with httpx.AsyncClient(timeout=30.0, headers=headers) as client:
        response = await client.get(f"{_root(api_base)}/v1/model/info")
        if response.status_code == 200 and isinstance(response.json().get("data"), list):
            for entry in response.json()["data"]:
                info = info_from_model_info(entry, family_overrides)
                if info is not None:
                    _merge(found, info)
            return found
        logger.info("%s has no /v1/model/info (%d)", api_base, response.status_code)
        response = await client.get(f"{_root(api_base)}/v1/models")
        response.raise_for_status()
        for entry in response.json().get("data", []):
            info = info_from_listing(entry, api_base, family_overrides)
            if info is not None:
                _merge(found, info)
    return found


def overlay(discovered: ModelInfo, explicit: ModelInfo) -> ModelInfo:
    """Apply the fields a caller set explicitly, for example from a lineup."""
    update = {
        field: getattr(explicit, field)
        for field in explicit.model_fields_set
        if field != "model_id"
    }
    return discovered.model_copy(update=update)


def with_flags(info: ModelInfo, flags: Mapping[str, bool]) -> ModelInfo:
    """Return ``info`` with measured capability flags added or removed."""
    unknown = set(flags) - set(_MEASURED_FLAGS)
    if unknown:
        raise ValueError(f"unknown capability flags: {sorted(unknown)}")
    capabilities = set(info.capabilities)
    for flag, supported in flags.items():
        if supported:
            capabilities.add(_MEASURED_FLAGS[flag])
        else:
            capabilities.discard(_MEASURED_FLAGS[flag])
    return info.model_copy(update={"capabilities": capabilities})
