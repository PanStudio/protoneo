"""Model identity: family, locality and served-model name matching.

``family`` feeds panel diversity and ``locality`` feeds the confidentiality
gate (I-11). Both are derived from facts the gateway can observe: the model
name and the host that serves it.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Mapping
from urllib.parse import urlparse

from protoneo.llm.types import Locality

__all__ = [
    "FAMILY_PREFIXES",
    "classify_locality",
    "model_family",
    "served_model_matches",
]

# Ordered: the first key found at a name boundary wins. Derivatives map to the
# family of their base weights (Qwopus and Ornith are Qwen fine-tunes).
FAMILY_PREFIXES: tuple[tuple[str, str], ...] = (
    ("nemotron", "nemotron"),
    ("deepseek", "deepseek"),
    ("qwopus", "qwen"),
    ("ornith", "qwen"),
    ("qwen", "qwen"),
    ("qwq", "qwen"),
    ("llama", "llama"),
    ("mistral", "mistral"),
    ("mixtral", "mistral"),
    ("magistral", "mistral"),
    ("devstral", "mistral"),
    ("codestral", "mistral"),
    ("gemma", "gemma"),
    ("gemini", "gemini"),
    ("gpt", "gpt"),
    ("claude", "claude"),
    ("phi", "phi"),
)

_LOOPBACK_NAMES = frozenset({"localhost", "localhost.localdomain", "ip6-localhost"})
# Provider prefixes that name a client adapter rather than a model.
_ADAPTER_PREFIXES = ("openai/", "litellm_proxy/", "hosted_vllm/", "lm_studio/")


def model_family(model: str, overrides: Mapping[str, str] | None = None) -> str:
    """Return the family of ``model`` from ``overrides`` or the prefix table."""
    if overrides and model in overrides:
        return overrides[model]
    name = model.rsplit("/", 1)[-1].lower()
    for key, family in FAMILY_PREFIXES:
        if re.search(rf"(?:^|[^a-z0-9]){re.escape(key)}", name):
            return family
    return "other"


def classify_locality(url: str | None) -> Locality:
    """Loopback hosts are ``local``, private ranges are ``lan``, the rest ``cloud``.

    A missing or unparseable URL is ``cloud`` so confidentiality fails closed.
    """
    if not url:
        return "cloud"
    host = (urlparse(url if "//" in url else f"//{url}").hostname or "").lower()
    if not host:
        return "cloud"
    if host in _LOOPBACK_NAMES:
        return "local"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return "lan" if host.endswith((".local", ".lan", ".internal")) else "cloud"
    if address.is_loopback:
        return "local"
    if address.is_private and not address.is_link_local:
        return "lan"
    return "cloud"


def _canonical(name: str) -> str:
    value = name.strip().lower()
    for prefix in _ADAPTER_PREFIXES:
        if value.startswith(prefix):
            return value[len(prefix) :]
    return value


def served_model_matches(requested: str, served: object) -> bool:
    """True when ``served`` names the requested model up to a provider prefix.

    ``gpu/m@q5`` matches ``openai/gpu/m@q5`` and the bare deployment
    ``m@q5``. It never matches another quantization or a longer name.
    An absent served name cannot be checked and is accepted.
    """
    if not isinstance(served, str) or not served.strip():
        return True
    want, got = _canonical(requested), _canonical(served)
    if want == got:
        return True
    return want.rsplit("/", 1)[-1] == got.rsplit("/", 1)[-1]
