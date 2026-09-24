"""Canonical JSON and hashing.

Canonical JSON is the one serialization used for hashes, cache keys and JSON
columns. Keys are sorted, there is no whitespace, floats use ``repr``, sets are
sorted, and pydantic models are dumped by alias. Equal values always produce
equal strings, whatever order their keys or set members were built in.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from datetime import date, datetime, time
from enum import Enum
from typing import Any

from pydantic import BaseModel

__all__ = ["canonical_json", "sha256_hex", "to_plain"]


def to_plain(obj: Any) -> Any:
    """Convert ``obj`` into plain JSON data with deterministic ordering.

    Pydantic models, mappings, sequences, sets, enums and datetimes are
    converted recursively. Sets become lists sorted by their canonical form.
    """
    if isinstance(obj, BaseModel):
        return to_plain(obj.model_dump(mode="python", by_alias=True))
    if isinstance(obj, Enum):
        return to_plain(obj.value)
    if obj is None or isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError(f"canonical JSON cannot encode non-finite float {obj!r}")
        return obj
    if isinstance(obj, (datetime, date, time)):
        return obj.isoformat()
    if isinstance(obj, Mapping):
        out: dict[str, Any] = {}
        for key, value in obj.items():
            if not isinstance(key, str):
                raise TypeError(
                    f"canonical JSON requires string keys, got {type(key).__name__}"
                )
            out[key] = to_plain(value)
        return out
    if isinstance(obj, (list, tuple)):
        return [to_plain(v) for v in obj]
    if isinstance(obj, (set, frozenset)):
        items = [to_plain(v) for v in obj]
        return sorted(items, key=_encode)
    raise TypeError(f"canonical JSON cannot encode {type(obj).__name__}")


def canonical_json(obj: Any) -> str:
    """Serialize ``obj`` to canonical JSON (sorted keys, no whitespace)."""
    return _encode(to_plain(obj))


def sha256_hex(data: str | bytes) -> str:
    """Hex SHA-256 of ``data``. Strings are encoded as UTF-8."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def _encode(value: Any) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, dict):
        parts = [
            f"{json.dumps(k, ensure_ascii=False)}:{_encode(value[k])}"
            for k in sorted(value)
        ]
        return "{" + ",".join(parts) + "}"
    if isinstance(value, list):
        return "[" + ",".join(_encode(v) for v in value) + "]"
    raise TypeError(f"canonical JSON cannot encode {type(value).__name__}")
