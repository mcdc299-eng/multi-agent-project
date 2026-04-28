from __future__ import annotations

from passlib.context import CryptContext
from fastapi.testclient import TestClient

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def test_auth_disabled_protected_endpoint_works(client: TestClient) -> None:
    r = client.get("/runs")
    assert r.status_code == 200


def test_auth_status_public_when_disabled(client: TestClient) -> None:
    r = client.get("/auth/status")
    assert r.status_code == 200
    body = r.json()
    assert body["auth_enabled"] is False
    assert body["authenticated"] is True
    assert body["mode"] == "disabled"


def test_auth_enabled_missing_config_reports_status(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_ENABLED", "true")
    monkeypatch.delenv("EXECUTION_CONSOLE_AUTH_USERNAME", raising=False)
    monkeypatch.delenv("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH", raising=False)
    monkeypatch.delenv("EXECUTION_CONSOLE_SESSION_SECRET", raising=False)
    r = client.get("/auth/status")
    assert r.status_code == 200
    body = r.json()
    assert body["auth_enabled"] is True
    assert body["misconfigured"] is True
    assert "missing required config" in (body.get("config_error") or "")


def test_auth_enabled_protected_requires_login(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_ENABLED", "true")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_USERNAME", "owner")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH", pwd_context.hash("pw123"))
    monkeypatch.setenv("EXECUTION_CONSOLE_SESSION_SECRET", "test-session-secret")
    r = client.get("/runs")
    assert r.status_code == 401


def test_auth_enabled_health_and_status_still_public(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_ENABLED", "true")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_USERNAME", "owner")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH", pwd_context.hash("pw123"))
    monkeypatch.setenv("EXECUTION_CONSOLE_SESSION_SECRET", "test-session-secret")
    h = client.get("/health")
    s = client.get("/auth/status")
    assert h.status_code == 200
    assert s.status_code == 200


def test_auth_login_bad_credentials_401(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_ENABLED", "true")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_USERNAME", "owner")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH", pwd_context.hash("pw123"))
    monkeypatch.setenv("EXECUTION_CONSOLE_SESSION_SECRET", "test-session-secret")
    r = client.post("/auth/login", json={"username": "owner", "password": "wrong"})
    assert r.status_code == 401


def test_auth_login_sets_cookie_and_allows_runs(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_ENABLED", "true")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_USERNAME", "owner")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH", pwd_context.hash("pw123"))
    monkeypatch.setenv("EXECUTION_CONSOLE_SESSION_SECRET", "test-session-secret")
    cookie_name = "execution_console_session"

    login = client.post("/auth/login", json={"username": "owner", "password": "pw123"})
    assert login.status_code == 200
    assert f"{cookie_name}=" in (login.headers.get("set-cookie") or "")

    runs = client.get("/runs")
    assert runs.status_code == 200


def test_auth_logout_clears_access(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_ENABLED", "true")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_USERNAME", "owner")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH", pwd_context.hash("pw123"))
    monkeypatch.setenv("EXECUTION_CONSOLE_SESSION_SECRET", "test-session-secret")

    login = client.post("/auth/login", json={"username": "owner", "password": "pw123"})
    assert login.status_code == 200
    assert client.get("/runs").status_code == 200

    logout = client.post("/auth/logout")
    assert logout.status_code == 200
    assert "execution_console_session=" in (logout.headers.get("set-cookie") or "")

    denied = client.get("/runs")
    assert denied.status_code == 401

