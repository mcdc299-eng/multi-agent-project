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


_VITE_DEV_PORTS: tuple[int, ...] = (5173, 5174, 5175, 5176, 5177, 5178)


def _default_cors_origins() -> tuple[str, ...]:
    """Origins for local Vite dev: IPv4, hostname, and IPv6 loopback (browsers may use any of these)."""
    out: list[str] = []
    for port in _VITE_DEV_PORTS:
        out.append(f"http://127.0.0.1:{port}")
        out.append(f"http://localhost:{port}")
        out.append(f"http://[::1]:{port}")
    return tuple(out)


def parse_cors_origins() -> list[str]:
    """Comma-separated EXECUTION_CONSOLE_CORS_ORIGINS, or local Vite defaults (never '*')."""
    raw = os.getenv("EXECUTION_CONSOLE_CORS_ORIGINS")
    if raw is None or not raw.strip():
        return list(_default_cors_origins())
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    return parts if parts else list(_default_cors_origins())


def _backend_port() -> int:
    v = os.getenv("EXECUTION_CONSOLE_BACKEND_PORT", "8000")
    try:
        return int(v.strip())
    except ValueError:
        return 8000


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

    cors_origins: list[str] = Field(default_factory=parse_cors_origins)
    cors_allow_credentials: bool = Field(
        # Frontend uses credentials: "include" for session cookies; explicit origins only (never '*').
        default_factory=lambda: _truthy_env("EXECUTION_CONSOLE_CORS_ALLOW_CREDENTIALS", True)
    )
    backend_host: str = Field(
        default_factory=lambda: os.getenv("EXECUTION_CONSOLE_BACKEND_HOST", "127.0.0.1").strip() or "127.0.0.1"
    )
    backend_port: int = Field(default_factory=_backend_port)
    auth_enabled: bool = Field(
        default_factory=lambda: _truthy_env("EXECUTION_CONSOLE_AUTH_ENABLED", False)
    )
    auth_username: str | None = Field(
        default_factory=lambda: _strip_or_none("EXECUTION_CONSOLE_AUTH_USERNAME")
    )
    auth_password_hash: str | None = Field(
        default_factory=lambda: _strip_or_none("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH")
    )
    session_secret: str | None = Field(
        default_factory=lambda: _strip_or_none("EXECUTION_CONSOLE_SESSION_SECRET")
    )
    session_cookie_name: str = Field(
        default_factory=lambda: (
            os.getenv("EXECUTION_CONSOLE_SESSION_COOKIE_NAME", "execution_console_session").strip()
            or "execution_console_session"
        )
    )
    session_ttl_hours: int = Field(
        default_factory=lambda: int(
            (os.getenv("EXECUTION_CONSOLE_SESSION_TTL_HOURS", "24").strip() or "24")
        )
    )
    cookie_secure: bool = Field(
        default_factory=lambda: _truthy_env("EXECUTION_CONSOLE_COOKIE_SECURE", False)
    )


def get_settings() -> Settings:
    """Read current process environment (and optional .env); safe to call after monkeypatch.setenv in tests."""
    _load_dotenv_if_available()
    return Settings()
