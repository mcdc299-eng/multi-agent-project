"""CORS and private-network access settings (Slice 7)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings, parse_cors_origins


def test_default_cors_origins_include_local_vite(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EXECUTION_CONSOLE_CORS_ORIGINS", raising=False)
    origins = parse_cors_origins()
    assert "http://127.0.0.1:5173" in origins
    assert "http://localhost:5173" in origins
    assert "http://[::1]:5173" in origins
    assert "http://127.0.0.1:5174" in origins


def test_default_cors_origins_exclude_wildcard(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EXECUTION_CONSOLE_CORS_ORIGINS", raising=False)
    origins = parse_cors_origins()
    assert "*" not in origins


def test_cors_origins_parse_comma_separated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "EXECUTION_CONSOLE_CORS_ORIGINS",
        "http://100.64.0.1:5173, http://192.168.1.10:5173",
    )
    origins = parse_cors_origins()
    assert origins == ["http://100.64.0.1:5173", "http://192.168.1.10:5173"]


def test_cors_allow_credentials_defaults_true(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EXECUTION_CONSOLE_CORS_ALLOW_CREDENTIALS", raising=False)
    assert get_settings().cors_allow_credentials is True


def test_cors_allow_credentials_can_disable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EXECUTION_CONSOLE_CORS_ALLOW_CREDENTIALS", "false")
    assert get_settings().cors_allow_credentials is False


def test_backend_bind_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EXECUTION_CONSOLE_BACKEND_HOST", raising=False)
    monkeypatch.delenv("EXECUTION_CONSOLE_BACKEND_PORT", raising=False)
    s = get_settings()
    assert s.backend_host == "127.0.0.1"
    assert s.backend_port == 8000


def test_health_still_ok(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json().get("status") == "ok"


def test_cors_reflects_allowed_origin_on_health(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EXECUTION_CONSOLE_CORS_ORIGINS", raising=False)
    r = client.get("/health", headers={"Origin": "http://127.0.0.1:5173"})
    assert r.status_code == 200
    assert r.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"


def test_cors_reflects_ipv6_loopback_origin_on_health(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EXECUTION_CONSOLE_CORS_ORIGINS", raising=False)
    r = client.get("/health", headers={"Origin": "http://[::1]:5173"})
    assert r.status_code == 200
    assert r.headers.get("access-control-allow-origin") == "http://[::1]:5173"
