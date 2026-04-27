from fastapi.testclient import TestClient


def _create_run(client: TestClient) -> str:
    r = client.post(
        "/runs",
        json={
            "raw_ask": "Add mock provider fanout and deterministic synthesis for the execution console.",
            "run_type": "implementation",
            "sensitivity": "project-related",
        },
    )
    assert r.status_code == 200
    return r.json()["id"]


def test_get_providers_lists_mock_capabilities(client: TestClient) -> None:
    r = client.get("/providers")
    assert r.status_code == 200
    caps = r.json()
    ids = {c["provider_id"] for c in caps}
    assert {"mock_architect", "mock_critic", "mock_implementer"}.issubset(ids)
    for c in caps:
        assert c["requires_external_network"] is False
        assert c["provider_type"] == "mock"
        assert c["cost_category"] == "free_local"


def test_fanout_saves_provider_runs(client: TestClient) -> None:
    run_id = _create_run(client)
    client.post(f"/runs/{run_id}/reframe")
    body = {
        "selected_providers": ["mock_architect", "mock_critic", "mock_implementer"],
        "provider_roles": {
            "mock_architect": "architect",
            "mock_critic": "critic",
            "mock_implementer": "implementer",
        },
    }
    fan = client.post(f"/runs/{run_id}/fanout", json=body)
    assert fan.status_code == 200
    data = fan.json()
    assert data["run_id"] == run_id
    assert len(data["provider_runs"]) == 3
    for pr in data["provider_runs"]:
        assert pr["status"] == "ok"
        assert pr["output"]
        assert pr["estimated_cost_usd"] == 0.0

    listed = client.get(f"/runs/{run_id}/provider-runs")
    assert listed.status_code == 200
    assert len(listed.json()) == 3


def test_fanout_invalid_provider_returns_400(client: TestClient) -> None:
    run_id = _create_run(client)
    fan = client.post(
        f"/runs/{run_id}/fanout",
        json={"selected_providers": ["not_a_real_provider"]},
    )
    assert fan.status_code == 400


def test_fanout_one_provider_error_continues(client: TestClient) -> None:
    run_id = _create_run(client)
    client.post(f"/runs/{run_id}/reframe")
    fan = client.post(
        f"/runs/{run_id}/fanout",
        json={
            "selected_providers": ["mock_architect", "mock_faulty", "mock_critic"],
            "provider_roles": {
                "mock_architect": "architect",
                "mock_faulty": "critic",
                "mock_critic": "critic",
            },
        },
    )
    assert fan.status_code == 200
    rows = fan.json()["provider_runs"]
    assert len(rows) == 3
    statuses = {r["provider_id"]: r["status"] for r in rows}
    assert statuses["mock_faulty"] == "error"
    assert statuses["mock_architect"] == "ok"


def test_synthesize_creates_response_and_artifact(client: TestClient) -> None:
    run_id = _create_run(client)
    client.post(f"/runs/{run_id}/reframe")
    client.post(
        f"/runs/{run_id}/fanout",
        json={
            "selected_providers": ["mock_architect", "mock_implementer"],
            "provider_roles": {"mock_architect": "architect", "mock_implementer": "implementer"},
        },
    )
    before = client.get(f"/runs/{run_id}/artifacts")
    n_before = len(before.json())

    syn = client.post(f"/runs/{run_id}/synthesize", json={})
    assert syn.status_code == 200
    body = syn.json()
    assert body["run_id"] == run_id
    assert body["best_answer"]
    assert body["why"]
    assert body["evidence_quality"] == "mock_deterministic_local — no live model evidence"
    assert body["compressed_output_type"]

    arts = client.get(f"/runs/{run_id}/artifacts")
    assert arts.status_code == 200
    assert len(arts.json()) == n_before + 1
    assert any(a["artifact_type"] == "synthesis_summary" for a in arts.json())


def test_synthesize_with_specific_provider_run_ids(client: TestClient) -> None:
    run_id = _create_run(client)
    client.post(f"/runs/{run_id}/reframe")
    fan = client.post(
        f"/runs/{run_id}/fanout",
        json={
            "selected_providers": ["mock_architect", "mock_critic"],
            "provider_roles": {"mock_architect": "architect", "mock_critic": "critic"},
        },
    )
    pr_ids = [r["id"] for r in fan.json()["provider_runs"]]
    syn = client.post(f"/runs/{run_id}/synthesize", json={"provider_run_ids": [pr_ids[0]]})
    assert syn.status_code == 200


def test_markdown_export_includes_provider_runs(client: TestClient) -> None:
    run_id = _create_run(client)
    client.post(f"/runs/{run_id}/reframe")
    client.post(
        f"/runs/{run_id}/fanout",
        json={
            "selected_providers": ["mock_implementer"],
            "provider_roles": {"mock_implementer": "implementer"},
        },
    )
    md = client.get(f"/runs/{run_id}/export/markdown")
    assert md.status_code == 200
    text = md.json()["content_markdown"]
    assert "## Provider Runs" in text
    assert "mock_implementer" in text


def test_json_export_includes_provider_runs(client: TestClient) -> None:
    run_id = _create_run(client)
    client.post(f"/runs/{run_id}/reframe")
    client.post(
        f"/runs/{run_id}/fanout",
        json={
            "selected_providers": ["mock_critic"],
            "provider_roles": {"mock_critic": "critic"},
        },
    )
    js = client.get(f"/runs/{run_id}/export/json")
    assert js.status_code == 200
    content = js.json()["content"]
    assert "provider_runs" in content
    assert len(content["provider_runs"]) >= 1
    assert content["provider_runs"][0]["provider_id"] == "mock_critic"
