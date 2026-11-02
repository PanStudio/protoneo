"""
LLM type definitions.
"""

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, model_serializer

from protoneo.core.spec import InferenceParams

Locality = Literal["local", "lan", "cloud"]


class ModelCapability(str, Enum):
    VISION = "vision"
    STRUCTURED_OUTPUT = "structured_output"
    FUNCTION_CALLING = "function_calling"
    STREAMING = "streaming"
    EXTENDED_THINKING = "extended_thinking"
    REASONING_CONTROL = "reasoning_control"


class ModelQuirk(str, Enum):
    """Provider/model response behaviors that affect request and output handling."""

    THINK_TAGS = "think_tags"
    THINKING_TAGS = "thinking_tags"
    REASONING_CONTENT_FIELD = "reasoning_content_field"
    HIDDEN_REASONING_FIELD = "hidden_reasoning_field"
    # LM Studio ignores chat_template_kwargs but honors reasoning_effort="none".
    REASONING_EFFORT_NONE = "reasoning_effort_none"


class StructuredOutputReliability(str, Enum):
    UNKNOWN = "unknown"
    BASIC = "basic"
    STRONG = "strong"


class LatencyClass(str, Enum):
    UNKNOWN = "unknown"
    FAST = "fast"
    BALANCED = "balanced"
    SLOW = "slow"


class ModelTier(str, Enum):
    """Where the model runs and how it's billed."""
    LOCAL = "local"           # Homelab nodes, no cost
    CLOUD_FREE = "cloud_free" # OpenRouter free tier
    CLOUD_API = "cloud_api"   # Standard API key billing
    SUBSCRIPTION = "subscription"  # Claude Max, ChatGPT Plus, etc.


class ModelInfo(BaseModel):
    """Describes a model's identity, routing, and capabilities."""

    model_id: str = Field(description="ProtoNeo model identifier used by agents")
    provider: str = Field(description="Provider name or endpoint id: lan-edge, localhost-lmstudio, openrouter, anthropic, openai, etc.")
    litellm_model: str | None = Field(
        default=None,
        description="LiteLLM model string if different from model_id (e.g. 'openai/Qwen35-Distilled-i1-Q4_K_M')",
    )
    api_base: str | None = Field(default=None, description="Per-model endpoint URL override")
    capabilities: set[ModelCapability] = Field(default_factory=set)
    quirks: set[ModelQuirk] = Field(default_factory=set)
    max_context: int = Field(default=0)
    speed_tps: int = Field(default=0, description="Approximate tokens per second for scheduling")
    latency_class: LatencyClass = Field(default=LatencyClass.UNKNOWN)
    structured_output: StructuredOutputReliability = Field(default=StructuredOutputReliability.UNKNOWN)
    runtime_location: str = Field(default="", description="localhost, lan, or remote")
    cost_per_input_token: float = 0.0
    cost_per_output_token: float = 0.0
    tier: ModelTier = Field(default=ModelTier.LOCAL, description="Billing tier for cost/privacy decisions")
    display_name: str = Field(default="", description="Human-readable name for UI display")
    family: str = Field(default="other", description="Model family, for panel diversity")
    # Unknown models count as cloud so a confidential run fails closed (I-11).
    locality: Locality = Field(default="cloud", description="local, lan or cloud")

    @property
    def tool_calling(self) -> bool:
        return ModelCapability.FUNCTION_CALLING in self.capabilities

    @property
    def json_schema(self) -> bool:
        return ModelCapability.STRUCTURED_OUTPUT in self.capabilities

    @property
    def vision(self) -> bool:
        return ModelCapability.VISION in self.capabilities

    @property
    def reasoning(self) -> bool:
        return bool(
            self.capabilities
            & {ModelCapability.EXTENDED_THINKING, ModelCapability.REASONING_CONTROL}
        )

    @property
    def context_window(self) -> int:
        return self.max_context

    @property
    def effective_model(self) -> str:
        """The model string to pass to LiteLLM."""
        return self.litellm_model or self.model_id

    @property
    def is_private(self) -> bool:
        """True if data stays on-prem (local endpoints only)."""
        return self.tier == ModelTier.LOCAL


class TokenUsage(BaseModel):
    """Token counts from a single LLM call."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    total_tokens: int = 0
    cost: float = 0.0


class LLMResponse(BaseModel):
    """Unified response from an LLM call."""

    content: str
    model: str
    usage: TokenUsage = Field(default_factory=TokenUsage)
    raw: dict[str, Any] = Field(default_factory=dict, exclude=True)


# Gateway contract (architecture section 13)


class _Wire(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ToolDef(_Wire):
    """The wire-level tool schema sent to a model. ``protoneo.tools`` converts to it."""

    name: str
    description: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)


class ToolCall(_Wire):
    """A native tool call emitted by a model (rule 12)."""

    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ChatMessage(_Wire):
    role: Literal["system", "user", "assistant", "tool"]
    content: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_call_id: str | None = None
    images: list[str] = Field(default_factory=list)
    """Data URLs sent after ``content``. Part of the cache key when present."""

    @model_serializer(mode="wrap")
    def _without_empty_images(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # A message with no images serializes as it always did, so every recorded
        # request and cassette key stays byte-identical.
        data: dict[str, Any] = handler(self)
        if not self.images:
            data.pop("images", None)
        return data


class JsonSchemaFormat(_Wire):
    """A ``response_format`` of type json_schema."""

    name: str
    json_schema: dict[str, Any]
    strict: bool = True


class LLMRequest(_Wire):
    model: str
    messages: list[ChatMessage]
    tools: list[ToolDef] = Field(default_factory=list)
    tool_choice: Literal["auto", "none", "required"] = "auto"
    response_format: JsonSchemaFormat | None = None
    inference: InferenceParams = Field(default_factory=InferenceParams)
    seed: int | None = None
    tags: dict[str, str] = Field(default_factory=dict)


class LLMResult(_Wire):
    content: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    finish_reason: str = "stop"
    usage: TokenUsage = Field(default_factory=TokenUsage)
    model_served: str
    latency_ms: int = 0
    cached: bool = False
