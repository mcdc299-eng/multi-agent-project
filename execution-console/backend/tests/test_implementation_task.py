from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_implementation_task_cursor() -> None:
    payload = {
        "reframed_prompt": "Implement endpoint changes with acceptance checks and verifier commands.",
        "target": "cursor",
    }
    response = client.post("/implementation-task", json=payload)
    body = response.json()
    assert response.status_code == 200
    assert body["target"] == "cursor"
    assert "Acceptance Criteria" in body["implementation_prompt"]


def test_implementation_task_copilot() -> None:
    payload = {
        "reframed_prompt": "Implement endpoint changes with acceptance checks and verifier commands.",
        "target": "copilot",
    }
    response = client.post("/implementation-task", json=payload)
    assert response.status_code == 200
    assert response.json()["target"] == "copilot"


def test_implementation_task_rejects_invalid_target() -> None:
    payload = {
        "reframed_prompt": "Implement endpoint changes with acceptance checks and verifier commands.",
        "target": "unknown_target",
    }
    response = client.post("/implementation-task", json=payload)
    assert response.status_code == 422
