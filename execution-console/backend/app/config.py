from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, Field


def _load_dotenv_if_available() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if env_path.is_file():
        load_dotenv(env_path)


def _truthy_env(name: str, default: bool = False) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def _strip_or_none(name: str) -> str | None:
    v = os.getenv(name)
    if v is None:
        return None
    s = v.strip()
    return s or None


class Settings(BaseModel):
    service_name: str = Field(default_factory=lambda: os.getenv("SERVICE_NAME", "execution-console"))
    api_title: str = Field(default_factory=lambda: os.getenv("API_TITLE", "Execution Console API"))
    api_version: str = Field(default_factory=lambda: os.getenv("API_VERSION", "0.1.0"))

    openai_api_key: str | None = Field(default_factory=lambda: _strip_or_none("OPENAI_API_KEY"))
    openai_model: str = Field(default_factory=lambda: os.getenv("OPENAI_MODEL") or "gpt-5.2")

    anthropic_api_key: str | None = Field(default_factory=lambda: _strip_or_none("ANTHROPIC_API_KEY"))
    anthropic_model: str = Field(
        default_factory=lambda: os.getenv("ANTHROPIC_MODEL") or "claude-sonnet-4-5"
    )

    enable_real_providers: bool = Field(default_factory=lambda: _truthy_env("ENABLE_REAL_PROVIDERS", False))


def get_settings() -> Settings:
    """Read current process environment (and optional .env); safe to call after monkeypatch.setenv in tests."""
    _load_dotenv_if_available()
    return Settings()
