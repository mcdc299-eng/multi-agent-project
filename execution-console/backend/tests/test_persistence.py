from pathlib import Path

from fastapi.testclient import TestClient


def _create_run(client: TestClient) -> str:
    response = client.post(
        "/runs",
        json={
            "raw_ask": "Build local persistence for runs and exports with clear validation steps.",
            "run_type": "implementation",
            "sensitivity": "project-related",
        },
    )
    assert response.status_code == 200
    return response.json()["id"]


def test_database_initialization(client: TestClient, tmp_path: Path) -> None:
    db_path = tmp_path / "test_execution_console.db"
    # Trigger lifespan startup via first request in fixture
    client.get("/health")
    assert db_path.exists()


def test_create_list_get_run(client: TestClient) -> None:
    run_id = _create_run(client)
    get_response = client.get(f"/runs/{run_id}")
    assert get_response.status_code == 200
    assert get_response.json()["id"] == run_id

    list_response = client.get("/runs")
    assert list_response.status_code == 200
    ids = [item["id"] for item in list_response.json()]
    assert run_id in ids


def test_run_reframe_stores_prompt(client: TestClient) -> None:
    run_id = _create_run(client)
    response = client.post(f"/runs/{run_id}/reframe")
    assert response.status_code == 200
    stored = client.get(f"/runs/{run_id}")
    assert stored.status_code == 200
    assert "Reframe this ask" in stored.json()["reframed_prompt"]


def test_run_compress_stores_result(client: TestClient) -> None:
    run_id = _create_run(client)
    response = client.post(f"/runs/{run_id}/compress")
    assert response.status_code == 200
    stored = client.get(f"/runs/{run_id}")
    body = stored.json()
    assert body["compressed_output_type"] == "implementation_task"
    assert body["compression_summary"] is not None


def test_run_implementation_task_stores_task_and_artifact(client: TestClient) -> None:
    run_id = _create_run(client)
    response = client.post(
        f"/runs/{run_id}/implementation-task",
        json={"target": "cursor"},
    )
    assert response.status_code == 200
    artifacts = client.get(f"/runs/{run_id}/artifacts")
    assert artifacts.status_code == 200
    assert len(artifacts.json()) >= 1
    assert artifacts.json()[0]["artifact_type"] == "implementation_prompt"


def test_create_and_list_artifact(client: TestClient) -> None:
    run_id = _create_run(client)
    create_response = client.post(
        f"/runs/{run_id}/artifacts",
        json={
            "artifact_type": "synthesis_summary",
            "title": "Manual synthesis",
            "content_markdown": "## Notes\nThis is a persisted artifact.",
        },
    )
    assert create_response.status_code == 200
    list_response = client.get(f"/runs/{run_id}/artifacts")
    assert list_response.status_code == 200
    assert any(item["title"] == "Manual synthesis" for item in list_response.json())


def test_export_markdown_includes_sections(client: TestClient) -> None:
    run_id = _create_run(client)
    client.post(f"/runs/{run_id}/reframe")
    client.post(f"/runs/{run_id}/compress")
    client.post(f"/runs/{run_id}/implementation-task", json={"target": "cursor"})
    response = client.get(f"/runs/{run_id}/export/markdown")
    assert response.status_code == 200
    content = response.json()["content_markdown"]
    assert "Raw ask" in content
    assert "Reframed Prompt" in content
    assert "Compression" in content
    assert "Implementation Tasks" in content
    assert "## Provider Runs" in content
    assert "## Synthesis artifacts" in content


def test_export_json_returns_structured_content(client: TestClient) -> None:
    run_id = _create_run(client)
    client.post(f"/runs/{run_id}/implementation-task", json={"target": "cursor"})
    response = client.get(f"/runs/{run_id}/export/json")
    assert response.status_code == 200
    content = response.json()["content"]
    assert "run" in content
    assert "implementation_tasks" in content
    assert "artifacts" in content
    assert "provider_runs" in content
    assert content["provider_runs"] == []


def test_invalid_run_id_returns_404(client: TestClient) -> None:
    response = client.get("/runs/not-a-real-run-id")
    assert response.status_code == 404
