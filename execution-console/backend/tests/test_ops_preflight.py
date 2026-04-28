from __future__ import annotations

from fastapi.testclient import TestClient


def test_ops_preflight_auth_disabled(client: TestClient) -> None:
    r = client.get("/ops/preflight")
    assert r.status_code == 200
    body = r.json()
    assert body["ready_for_vps_trial"] is False
    assert body["checks"]["auth_enabled"] is False
    assert isinstance(body["warnings"], list)


def test_ops_preflight_requires_auth_when_enabled(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_ENABLED", "true")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_USERNAME", "owner")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH", "$pbkdf2-sha256$29000$k4wxJsQYw7gXgvA.p5QyJg$9sX2kYfqoL7I6f5NSeA0wYQQbmx4QW8qk7mDX5AUrM8")
    monkeypatch.setenv("EXECUTION_CONSOLE_SESSION_SECRET", "ops-preflight-secret")
    denied = client.get("/ops/preflight")
    assert denied.status_code == 401

