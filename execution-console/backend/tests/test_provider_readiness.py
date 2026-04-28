"""Real-provider readiness and stateless smoke-test endpoints (no live network in CI)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def test_providers_readiness_default_no_keys(client: TestClient) -> None:
    r = client.get("/providers/readiness")
    assert r.status_code == 200
    body = r.json()
    assert body["real_providers_enabled"] is False
    assert body["can_run_real_smoke"] is False
    assert isinstance(body["notes"], list)
    provs = body["providers"]
    assert len(provs) == 2
    ids = {p["provider_id"] for p in provs}
    assert ids == {"openai_responses", "anthropic_messages"}
    for p in provs:
        assert p["enabled"] is False
        assert p["requires_external_network"] is True
        assert p["disabled_reason"]
    low = r.text.lower()
    assert "sk-" not in low
    assert "openai_api_key" not in low
    assert "anthropic_api_key" not in low


def test_providers_readiness_no_secret_fields(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_REAL_PROVIDERS", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-test-key-do-not-log")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret-test")
    r = client.get("/providers/readiness")
    assert r.status_code == 200
    text = r.text
    assert "sk-secret-test-key-do-not-log" not in text
    assert "sk-ant-secret-test" not in text
    body = r.json()
    assert body["real_providers_enabled"] is True
    assert body["can_run_real_smoke"] is True
    o = next(p for p in body["providers"] if p["provider_id"] == "openai_responses")
    a = next(p for p in body["providers"] if p["provider_id"] == "anthropic_messages")
    assert o["configured"] is True and o["enabled"] is True
    assert a["configured"] is True and a["enabled"] is True


def test_smoke_test_rejects_mocks(client: TestClient) -> None:
    r = client.post(
        "/providers/smoke-test",
        json={
            "selected_providers": ["mock_chatgpt"],
            "external_provider_confirmation": True,
        },
    )
    assert r.status_code == 400
    assert "smoke_test_real_only" in (r.json().get("detail") or "")


def test_smoke_test_requires_confirmation(client: TestClient) -> None:
    r = client.post(
        "/providers/smoke-test",
        json={
            "selected_providers": ["openai_responses"],
            "external_provider_confirmation": False,
        },
    )
    assert r.status_code == 400
    assert "external_provider_confirmation_required" in (r.json().get("detail") or "")


def test_smoke_test_disabled_provider_no_network_call(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    class BoomOpenAI:
        def __init__(self, **kwargs):
            calls.append(1)
            _ = kwargs

    monkeypatch.setattr("app.providers.openai_provider.openai.OpenAI", BoomOpenAI)

    r = client.post(
        "/providers/smoke-test",
        json={
            "selected_providers": ["openai_responses"],
            "external_provider_confirmation": True,
        },
    )
    assert r.status_code == 200
    assert calls == []
    res = r.json()["results"]
    assert len(res) == 1
    assert res[0]["status"] == "error"
    assert res[0]["output"] is None
    assert res[0]["error"]


def test_smoke_test_openai_monkeypatched_success(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_REAL_PROVIDERS", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai")

    class FakeResponse:
        output_text = "Smoke OK from fake OpenAI."

    class FakeResponses:
        def create(self, **kwargs):
            _ = kwargs
            return FakeResponse()

    class FakeOpenAI:
        def __init__(self, **kwargs):
            _ = kwargs
            self.responses = FakeResponses()

    monkeypatch.setattr("app.providers.openai_provider.openai.OpenAI", FakeOpenAI)

    r = client.post(
        "/providers/smoke-test",
        json={
            "selected_providers": ["openai_responses"],
            "external_provider_confirmation": True,
        },
    )
    assert r.status_code == 200
    row = r.json()["results"][0]
    assert row["status"] == "success"
    assert "fake OpenAI" in (row["output"] or "")
    assert row["error"] is None
    assert row["latency_ms"] is not None


def test_smoke_test_anthropic_monkeypatched_success(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_REAL_PROVIDERS", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-anthropic")

    class FakeTextBlock:
        type = "text"
        text = "Smoke OK from fake Anthropic."

    class FakeMessage:
        content = [FakeTextBlock()]

    class FakeMessages:
        def create(self, **kwargs):
            _ = kwargs
            return FakeMessage()

    class FakeAnthropic:
        def __init__(self, **kwargs):
            _ = kwargs
            self.messages = FakeMessages()

    monkeypatch.setattr("app.providers.anthropic_provider.anthropic.Anthropic", FakeAnthropic)

    r = client.post(
        "/providers/smoke-test",
        json={
            "selected_providers": ["anthropic_messages"],
            "external_provider_confirmation": True,
        },
    )
    assert r.status_code == 200
    row = r.json()["results"][0]
    assert row["status"] == "success"
    assert "fake Anthropic" in (row["output"] or "")
    assert row["error"] is None
