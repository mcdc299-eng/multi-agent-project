"""Provider policy endpoint and sensitivity rules (no external HTTP)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def _run(client: TestClient, sensitivity: str) -> str:
    r = client.post(
        "/runs",
        json={
            "raw_ask": "Policy test run for external provider confirmation behavior.",
            "run_type": "implementation",
            "sensitivity": sensitivity,
        },
    )
    assert r.status_code == 200
    return r.json()["id"]


def test_provider_policy_mocks_never_require_confirmation(client: TestClient) -> None:
    rid = _run(client, "sensitive")
    pol = client.post(
        f"/runs/{rid}/provider-policy",
        json={"selected_providers": ["mock_architect", "mock_claude"]},
    )
    assert pol.status_code == 200
    body = pol.json()
    assert body["run_id"] == rid
    assert body["sensitivity"] == "sensitive"
    assert body["requires_any_confirmation"] is False
    for d in body["decisions"]:
        assert d["requires_confirmation"] is False
        assert d["allowed"] is True
        assert d["warning_level"] == "none"


def test_provider_policy_shareable_external_no_confirmation(client: TestClient) -> None:
    rid = _run(client, "shareable")
    pol = client.post(
        f"/runs/{rid}/provider-policy",
        json={"selected_providers": ["openai_responses"]},
    )
    assert pol.status_code == 200
    d = pol.json()["decisions"][0]
    assert d["provider_id"] == "openai_responses"
    assert d["requires_confirmation"] is False
    assert d["allowed"] is True
    assert d["warning_level"] == "none"
    assert pol.json()["requires_any_confirmation"] is False


def test_provider_policy_project_related_external_info(client: TestClient) -> None:
    rid = _run(client, "project-related")
    pol = client.post(
        f"/runs/{rid}/provider-policy",
        json={"selected_providers": ["openai_responses"]},
    )
    assert pol.status_code == 200
    d = pol.json()["decisions"][0]
    assert d["requires_confirmation"] is False
    assert d["allowed"] is True
    assert d["warning_level"] == "info"


@pytest.mark.parametrize(
    "sensitivity,expected_level",
    [
        ("work-related", "caution"),
        ("private", "caution"),
        ("sensitive", "high"),
    ],
)
def test_provider_policy_restricted_sensitivities_require_confirmation(
    client: TestClient, sensitivity: str, expected_level: str
) -> None:
    rid = _run(client, sensitivity)
    pol = client.post(
        f"/runs/{rid}/provider-policy",
        json={"selected_providers": ["openai_responses"]},
    )
    assert pol.status_code == 200
    d = pol.json()["decisions"][0]
    assert d["requires_confirmation"] is True
    assert d["allowed"] is False
    assert d["warning_level"] == expected_level
    assert pol.json()["requires_any_confirmation"] is True


def test_provider_policy_unknown_provider_in_list(client: TestClient) -> None:
    rid = _run(client, "shareable")
    pol = client.post(
        f"/runs/{rid}/provider-policy",
        json={"selected_providers": ["mock_architect", "not_registered_xyz"]},
    )
    assert pol.status_code == 200
    by_id = {x["provider_id"]: x for x in pol.json()["decisions"]}
    assert by_id["mock_architect"]["requires_confirmation"] is False
    assert by_id["not_registered_xyz"]["allowed"] is False
    assert "Unknown provider id" in by_id["not_registered_xyz"]["reason"]
