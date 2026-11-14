"""Route-prefix dispatch across gateways, and the stand-in for a missing gateway.

``CompositeGateway`` sends ``codex/`` routes to the subscription adapter and
every other route to the default gateway (normally ``LiteLLMGateway``).
``UnavailableGateway`` is the default when the server started without a
reachable gateway: each call fails with ``GatewayUnavailable`` naming why,
while subscription routes keep working.
"""

from __future__ import annotations

from collections.abc import Mapping

from protoneo.core.errors import GatewayUnavailable
from protoneo.llm.gateway import LLMGateway, TokenCallback
from protoneo.llm.model_identity import model_family
from protoneo.llm.types import LLMRequest, LLMResult, ModelInfo, ModelTier

__all__ = ["CompositeGateway", "UnavailableGateway"]


class CompositeGateway:
    """Dispatches by route prefix; the first matching prefix wins."""

    def __init__(self, default: LLMGateway, routes: Mapping[str, LLMGateway]) -> None:
        self.default = default
        self.routes = dict(routes)

    def target(self, model: str) -> LLMGateway:
        for prefix, gateway in self.routes.items():
            if model.startswith(prefix):
                return gateway
        return self.default

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        return await self.target(req.model).generate(req, on_token=on_token)

    def capabilities(self, model: str) -> ModelInfo:
        return self.target(model).capabilities(model)


class UnavailableGateway:
    """A gateway that could not be reached or configured at startup."""

    def __init__(self, reason: str, models: Mapping[str, ModelInfo] | None = None) -> None:
        self.reason = reason
        self._models = dict(models or {})

    def declare(self, model_info: Mapping[str, ModelInfo]) -> None:
        self._models.update(model_info)

    def capabilities(self, model: str) -> ModelInfo:
        known = self._models.get(model)
        if known is not None:
            return known
        return ModelInfo(
            model_id=model, provider="gateway", family=model_family(model),
            locality="cloud", tier=ModelTier.CLOUD_API,
        )  # fmt: skip

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        raise GatewayUnavailable(f"no model gateway for {req.model!r}: {self.reason}")
