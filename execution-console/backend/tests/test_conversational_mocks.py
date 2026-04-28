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
_LEAK_TERMS = (
    "run type:",
    "sensitivity:",
    "raw ask:",
    "reframe this ask",
    "acceptance criteria",
    "verification commands",
    "stop conditions",
)
_DEBUG_TERMS = (
    "fingerprint",
    "deterministic mock",
    "mock_chatgpt",
    "mock_claude",
    "mock_gemini",
    "mock_generalist",
    "mock_critic",
    "mock_recommender",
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
            "selected_providers": ["mock_chatgpt", "mock_claude", "mock_gemini"],
            "provider_roles": {
                "mock_chatgpt": "researcher",
                "mock_claude": "critic",
                "mock_gemini": "synthesizer",
            },
        },
    )
    assert fan.status_code == 200
    rows = fan.json()["provider_runs"]
    assert len(rows) == 3
    for pr in rows:
        assert pr["status"] == "success"
        text = (pr.get("output") or "").lower()
        for bad in _REPO_SCAFFOLD_TERMS:
            assert bad not in text, f"{bad!r} should not appear in {pr['provider_id']}"
        for leak in _LEAK_TERMS:
            assert leak not in text, f"{leak!r} should not leak into {pr['provider_id']}"
        for dbg in _DEBUG_TERMS:
            assert dbg not in text, f"{dbg!r} should not appear in {pr['provider_id']}"
        assert any(term in text for term in _RELEVANT_TERMS), f"expected domain terms in {pr['provider_id']}"

    syn = client.post(f"/runs/{run_id}/synthesize", json={})
    assert syn.status_code == 200
    body = syn.json()
    merged = (body.get("best_answer") or "").lower()
    why = (body.get("why") or "").lower()
    disagreements = (body.get("important_disagreements") or "").lower()
    for blob in (merged, why, disagreements):
        for bad in _REPO_SCAFFOLD_TERMS:
            assert bad not in blob
        for leak in _LEAK_TERMS:
            assert leak not in blob
        for dbg in _DEBUG_TERMS:
            assert dbg not in blob
    assert "laptop" in merged or "budget" in merged or "price" in merged or "$2,000" in merged or "2000" in merged
    assert body["evidence_quality"].startswith("Merged from the selected models")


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


def test_extract_user_question_strips_reframe_wrapper() -> None:
    from app.providers.mock_providers import extract_user_question

    block = (
        "Run Type: decision\n"
        "Sensitivity: project-related\n"
        "Raw Ask: best laptops under $2000\n\n"
        "Reframe this ask into an execution-ready plan with acceptance criteria."
    )
    assert extract_user_question(block).strip() == "best laptops under $2000"
