"""User-facing mock agents should answer general questions, not repo-scaffold boilerplate."""

from __future__ import annotations

from fastapi.testclient import TestClient

_REPO_SCAFFOLD_TERMS = (
    "provider abstraction",
    "run-scoped storage",
    "backend tests",
    "fanout orchestration",
)
_RELEVANT_TERMS = (
    "laptop",
    "budget",
    "use case",
    "battery",
    "performance",
    "price",
    "gpu",
    "os",
    "operating system",
)


def _create_run_laptop(client: TestClient) -> str:
    r = client.post(
        "/runs",
        json={
            "raw_ask": "What are the best laptops under $2000 for mixed work and light gaming?",
            "run_type": "research",
            "sensitivity": "project-related",
        },
    )
    assert r.status_code == 200
    return r.json()["id"]


def test_laptop_question_mock_agents_avoid_repo_scaffold(client: TestClient) -> None:
    run_id = _create_run_laptop(client)
    assert client.post(f"/runs/{run_id}/reframe").status_code == 200
    fan = client.post(
        f"/runs/{run_id}/fanout",
        json={
            "selected_providers": ["mock_generalist", "mock_critic", "mock_recommender"],
            "provider_roles": {
                "mock_generalist": "researcher",
                "mock_critic": "critic",
                "mock_recommender": "synthesizer",
            },
        },
    )
    assert fan.status_code == 200
    rows = fan.json()["provider_runs"]
    assert len(rows) == 3
    combined = ""
    for pr in rows:
        assert pr["status"] == "success"
        text = (pr.get("output") or "").lower()
        combined += text + "\n"
        for bad in _REPO_SCAFFOLD_TERMS:
            assert bad not in text, f"{bad!r} should not appear in {pr['provider_id']}"
        assert any(term in text for term in _RELEVANT_TERMS), f"expected domain terms in {pr['provider_id']}"

    syn = client.post(f"/runs/{run_id}/synthesize", json={})
    assert syn.status_code == 200
    body = syn.json()
    merged = (body.get("best_answer") or "").lower()
    for bad in _REPO_SCAFFOLD_TERMS:
        assert bad not in merged
    assert "laptop" in merged or "budget" in merged or "price" in merged


def test_scaffold_mocks_still_emit_regression_markers(client: TestClient) -> None:
    run_id = client.post(
        "/runs",
        json={
            "raw_ask": "best laptops under $2000",
            "run_type": "research",
            "sensitivity": "project-related",
        },
    ).json()["id"]
    client.post(f"/runs/{run_id}/reframe")
    fan = client.post(
        f"/runs/{run_id}/fanout",
        json={
            "selected_providers": ["mock_architect", "mock_implementer"],
            "provider_roles": {"mock_architect": "architect", "mock_implementer": "implementer"},
        },
    )
    assert fan.status_code == 200
    text = "\n".join((r.get("output") or "") for r in fan.json()["provider_runs"]).lower()
    assert "provider abstraction" in text
    assert "fanout orchestration" in text
