from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_reframe_accepts_valid_values() -> None:
    payload = {
        "raw_ask": "Help me implement a small endpoint with clear checks.",
        "run_type": "implementation",
        "sensitivity": "project-related",
    }
    response = client.post("/prompts/reframe", json=payload)
    body = response.json()
    assert response.status_code == 200
    assert "reframed_prompt" in body
    assert body["desired_outcome"].startswith("Produce a implementation")


def test_reframe_rejects_invalid_run_type() -> None:
    payload = {
        "raw_ask": "Need help with next steps",
        "run_type": "invalid-type",
        "sensitivity": "project-related",
    }
    response = client.post("/prompts/reframe", json=payload)
    assert response.status_code == 422
