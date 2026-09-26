"""Small validated server configuration: CLI, environment, TOML, defaults."""

from __future__ import annotations

import os
import sys
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from protoneo.store.paths import protoneo_home


class ServerSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    host: str = "127.0.0.1"
    port: int = Field(default=5002, ge=1, le=65535)
    allow_remote: bool = False
    data_root: Path = Field(default_factory=protoneo_home)
    apps: list[str] = Field(default_factory=list)
    lineup: str | None = None
    provider_url: str | None = None

    @field_validator("provider_url")
    @classmethod
    def validate_provider_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("provider_url must be an HTTP or HTTPS endpoint")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError(
                "provider_url must not contain credentials, query, or fragment; "
                "use LLM_API_KEY for credentials"
            )
        return value


def config_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", str(Path.home() / "AppData/Roaming")))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    return base / "protoneo/config.toml"


def load_settings(cli: dict[str, Any]) -> ServerSettings:
    explicit = cli.get("config") or os.environ.get("PROTONEO_CONFIG")
    path = Path(explicit).expanduser().resolve() if explicit else config_path()
    values: dict[str, Any] = {}
    if explicit or path.exists():
        with path.open("rb") as stream:
            values.update(tomllib.load(stream))
        if "data_root" in values:
            root = Path(values["data_root"]).expanduser()
            values["data_root"] = root if root.is_absolute() else path.parent / root
    environment = {
        "host": "PROTONEO_HOST",
        "port": "PROTONEO_PORT",
        "allow_remote": "PROTONEO_ALLOW_REMOTE",
        "data_root": "PROTONEO_HOME",
        "apps": "PROTONEO_APPS",
        "lineup": "PROTONEO_LINEUP",
        "provider_url": "LLM_BASE_URL",
    }
    for key, name in environment.items():
        if name in os.environ:
            raw = os.environ[name]
            values[key] = (
                [item.strip() for item in raw.split(",") if item.strip()] if key == "apps" else raw
            )
    for key in environment:
        if cli.get(key) is not None:
            values[key] = cli[key]
    settings = ServerSettings.model_validate(values)
    return settings.model_copy(update={"data_root": settings.data_root.expanduser().resolve()})
