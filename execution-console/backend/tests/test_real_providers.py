"""Real provider adapters: monkeypatched only — no network or API keys required."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def _run_id(client: TestClient) -> str:
    r = client.post(
        "/runs",
        json={
            "raw_ask": "Exercise OpenAI and Anthropic adapters with fakes for unit tests.",
            "run_type": "implementation",
            "sensitivity": "project-related",
        },
    )
    assert r.status_code == 200
    return r.json()["id"]


def test_openai_fanout_monkeypatched_success(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_REAL_PROVIDERS", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai")

    class FakeResponse:
        output_text = "Hello from fake OpenAI Responses output."

    class FakeResponses:
        def create(self, **kwargs):
            _ = kwargs
            return FakeResponse()

    class FakeOpenAI:
        def __init__(self, **kwargs):
            _ = kwargs
            self.responses = FakeResponses()

    monkeypatch.setattr("app.providers.openai_provider.openai.OpenAI", FakeOpenAI)

    rid = _run_id(client)
    client.post(f"/runs/{rid}/reframe")
    fan = client.post(
        f"/runs/{rid}/fanout",
        json={
            "selected_providers": ["openai_responses"],
            "provider_roles": {"openai_responses": "architect"},
        },
    )
    assert fan.status_code == 200
    pr = fan.json()["provider_runs"][0]
    assert pr["status"] == "success"
    assert "fake OpenAI" in (pr["output"] or "")
    assert pr["estimated_cost_usd"] is None


def test_anthropic_fanout_monkeypatched_success(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_REAL_PROVIDERS", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-anthropic")

    class FakeTextBlock:
        type = "text"
        text = "Hello from fake Anthropic Messages output."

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

    rid = _run_id(client)
    client.post(f"/runs/{rid}/reframe")
    fan = client.post(
        f"/runs/{rid}/fanout",
        json={
            "selected_providers": ["anthropic_messages"],
            "provider_roles": {"anthropic_messages": "implementer"},
        },
    )
    assert fan.status_code == 200
    pr = fan.json()["provider_runs"][0]
    assert pr["status"] == "success"
    assert "fake Anthropic" in (pr["output"] or "")
    assert pr["estimated_cost_usd"] is None


def test_sensitive_openai_blocked_without_confirmation(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_REAL_PROVIDERS", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai")
    calls: list[int] = []

    class FakeResponses:
        def create(self, **kwargs):
            calls.append(1)
            raise AssertionError("OpenAI should not be called when confirmation is missing")

    class FakeOpenAI:
        def __init__(self, **kwargs):
            _ = kwargs
            self.responses = FakeResponses()

    monkeypatch.setattr("app.providers.openai_provider.openai.OpenAI", FakeOpenAI)

    r = client.post(
        "/runs",
        json={
            "raw_ask": "Sensitive run must gate external fanout until user confirms.",
            "run_type": "implementation",
            "sensitivity": "sensitive",
        },
    )
    rid = r.json()["id"]
    client.post(f"/runs/{rid}/reframe")
    fan = client.post(
        f"/runs/{rid}/fanout",
        json={
            "selected_providers": ["openai_responses"],
            "provider_roles": {"openai_responses": "architect"},
            "external_provider_confirmation": False,
        },
    )
    assert fan.status_code == 200
    pr = fan.json()["provider_runs"][0]
    assert pr["status"] == "error"
    assert "external_provider_blocked:" in (pr["error"] or "")
    assert "sensitive" in (pr["error"] or "")
    assert calls == []


def test_sensitive_mixed_mock_and_openai_blocks_only_external_without_confirmation(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENABLE_REAL_PROVIDERS", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai")

    class FakeResponses:
        def create(self, **kwargs):
            raise AssertionError("should not call OpenAI without confirmation")

    class FakeOpenAI:
        def __init__(self, **kwargs):
            _ = kwargs
            self.responses = FakeResponses()

    monkeypatch.setattr("app.providers.openai_provider.openai.OpenAI", FakeOpenAI)

    r = client.post(
        "/runs",
        json={
            "raw_ask": "Mixed fanout: mock proceeds, external blocked without confirmation.",
            "run_type": "implementation",
            "sensitivity": "sensitive",
        },
    )
    rid = r.json()["id"]
    client.post(f"/runs/{rid}/reframe")
    fan = client.post(
        f"/runs/{rid}/fanout",
        json={
            "selected_providers": ["mock_critic", "openai_responses"],
            "provider_roles": {"mock_critic": "critic", "openai_responses": "architect"},
        },
    )
    assert fan.status_code == 200
    by_pid = {x["provider_id"]: x for x in fan.json()["provider_runs"]}
    assert by_pid["mock_critic"]["status"] == "success"
    assert by_pid["openai_responses"]["status"] == "error"
    assert "external_provider_blocked:" in (by_pid["openai_responses"].get("error") or "")


def test_sensitive_openai_with_confirmation_calls_adapter(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_REAL_PROVIDERS", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai")

    class FakeResponse:
        output_text = "confirmed external call ok"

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
        "/runs",
        json={
            "raw_ask": "Sensitive run with explicit confirmation may call external adapter.",
            "run_type": "implementation",
            "sensitivity": "sensitive",
        },
    )
    rid = r.json()["id"]
    client.post(f"/runs/{rid}/reframe")
    fan = client.post(
        f"/runs/{rid}/fanout",
        json={
            "selected_providers": ["openai_responses"],
            "provider_roles": {"openai_responses": "architect"},
            "external_provider_confirmation": True,
            "confirmation_note": "test confirm",
        },
    )
    assert fan.status_code == 200
    pr = fan.json()["provider_runs"][0]
    assert pr["status"] == "success"
    assert "confirmed external" in (pr["output"] or "")


def test_openai_client_exception_fanout_continues(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_REAL_PROVIDERS", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai")

    class BoomResponses:
        def create(self, **kwargs):
            raise RuntimeError("simulated openai failure")

    class FakeOpenAI:
        def __init__(self, **kwargs):
            _ = kwargs
            self.responses = BoomResponses()

    monkeypatch.setattr("app.providers.openai_provider.openai.OpenAI", FakeOpenAI)

    rid = _run_id(client)
    client.post(f"/runs/{rid}/reframe")
    fan = client.post(
        f"/runs/{rid}/fanout",
        json={
            "selected_providers": ["openai_responses", "mock_critic"],
            "provider_roles": {"openai_responses": "architect", "mock_critic": "critic"},
        },
    )
    assert fan.status_code == 200
    by_pid = {r["provider_id"]: r for r in fan.json()["provider_runs"]}
    assert by_pid["openai_responses"]["status"] == "error"
    assert by_pid["mock_critic"]["status"] == "success"


def test_provider_prompting_includes_role_and_compression_rules() -> None:
    from app.services.provider_prompting import build_provider_instructions

    text = build_provider_instructions("critic")
    assert "Multi-Agent Execution Console" in text
    assert "critic" in text
    assert "defer-with-reason" in text or "defer" in text
