"""Conversation lineage privacy policy using synthetic prompts and fake provider clients."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

_PRIVATE_SENTINEL = "SYNTHETIC_PRIVATE_CONTEXT_7Q4X"


def _create_run(client: TestClient, message: str, sensitivity: str) -> dict:
    response = client.post(
        "/runs",
        json={"raw_ask": message, "run_type": "research", "sensitivity": sensitivity},
    )
    assert response.status_code == 200
    return response.json()


def _fake_openai(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Enable the adapter with a dummy test key and capture inputs without network access."""
    monkeypatch.setenv("ENABLE_REAL_PROVIDERS", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-only-not-a-real-key")
    captured_inputs: list[str] = []

    class FakeResponse:
        output_text = "Synthetic fake-provider reply."

    class FakeResponses:
        def create(self, **kwargs):
            captured_inputs.append(kwargs["input"])
            return FakeResponse()

    class FakeOpenAI:
        def __init__(self, **kwargs):
            _ = kwargs
            self.responses = FakeResponses()

    monkeypatch.setattr("app.providers.openai_provider.openai.OpenAI", FakeOpenAI)
    return captured_inputs


def _follow_up(client: TestClient, parent_id: str, message: str, sensitivity: str) -> dict:
    response = client.post(
        f"/runs/{parent_id}/follow-up",
        json={"message": message, "sensitivity": sensitivity},
    )
    assert response.status_code == 200
    return response.json()


def test_strictest_sensitivity_inherited_across_multiple_turns_and_blocks_external(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured_inputs = _fake_openai(monkeypatch)
    first = _create_run(client, f"Remember this synthetic marker: {_PRIVATE_SENTINEL}", "sensitive")
    second = _follow_up(client, first["id"], "A synthetic follow-up", "shareable")
    latest = _follow_up(client, second["id"], "Another synthetic follow-up", "shareable")

    policy = client.post(
        f"/runs/{latest['id']}/provider-policy",
        json={"selected_providers": ["openai_responses"]},
    )
    assert policy.status_code == 200
    assert policy.json()["sensitivity"] == "sensitive"
    assert policy.json()["requires_any_confirmation"] is True

    blocked = client.post(
        f"/runs/{latest['id']}/fanout",
        json={
            "selected_providers": ["openai_responses"],
            "provider_roles": {"openai_responses": "researcher"},
            "external_provider_confirmation": False,
        },
    )
    assert blocked.status_code == 200
    blocked_provider_run = blocked.json()["provider_runs"][0]
    assert blocked_provider_run["status"] == "error"
    assert "external_provider_blocked:" in blocked_provider_run["error"]
    assert "sensitive" in blocked_provider_run["error"]
    assert captured_inputs == []

    local_mock = client.post(
        f"/runs/{latest['id']}/fanout",
        json={
            "selected_providers": ["mock_claude"],
            "provider_roles": {"mock_claude": "critic"},
        },
    )
    assert local_mock.status_code == 200
    assert local_mock.json()["provider_runs"][0]["status"] == "success"
    assert captured_inputs == []


def test_each_confirmed_sensitive_send_includes_prior_context_only_via_fake_provider(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured_inputs = _fake_openai(monkeypatch)
    first = _create_run(client, f"Synthetic private detail: {_PRIVATE_SENTINEL}", "private")
    latest = _follow_up(client, first["id"], "Synthetic continuation", "shareable")

    confirmed = client.post(
        f"/runs/{latest['id']}/fanout",
        json={
            "selected_providers": ["openai_responses"],
            "provider_roles": {"openai_responses": "researcher"},
            "external_provider_confirmation": True,
        },
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["provider_runs"][0]["status"] == "success"
    assert len(captured_inputs) == 1
    assert _PRIVATE_SENTINEL in captured_inputs[0]
    assert "Current user message:" in captured_inputs[0]


def test_new_shareable_conversation_does_not_inherit_prior_consent_or_sensitivity(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured_inputs = _fake_openai(monkeypatch)
    sensitive_parent = _create_run(client, f"Synthetic private detail: {_PRIVATE_SENTINEL}", "sensitive")
    _follow_up(client, sensitive_parent["id"], "Synthetic continuation", "shareable")
    independent = _create_run(client, "Independent synthetic shareable topic", "shareable")

    policy = client.post(
        f"/runs/{independent['id']}/provider-policy",
        json={"selected_providers": ["openai_responses"]},
    )
    assert policy.status_code == 200
    assert policy.json()["sensitivity"] == "shareable"
    assert policy.json()["requires_any_confirmation"] is False

    response = client.post(
        f"/runs/{independent['id']}/fanout",
        json={
            "selected_providers": ["openai_responses"],
            "provider_roles": {"openai_responses": "researcher"},
            "external_provider_confirmation": False,
        },
    )
    assert response.status_code == 200
    assert response.json()["provider_runs"][0]["status"] == "success"
    assert len(captured_inputs) == 1
    assert _PRIVATE_SENTINEL not in captured_inputs[0]
    assert "Independent synthetic shareable topic" in captured_inputs[0]
