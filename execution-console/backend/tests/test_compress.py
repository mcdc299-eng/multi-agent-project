from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_compress_returns_implementation_task_for_implementation_run() -> None:
    payload = {
        "run_type": "implementation",
        "input_text": "Implement a compact service layer and verify endpoint behavior with tests.",
    }
    response = client.post("/runs/compress", json=payload)
    body = response.json()
    assert response.status_code == 200
    assert body["compressed_output_type"] == "implementation_task"
    assert "summary" in body


def test_compress_defers_for_unclear_input() -> None:
    payload = {"run_type": "decision", "input_text": "help?"}
    response = client.post("/runs/compress", json=payload)
    assert response.status_code == 200
    assert response.json()["compressed_output_type"] == "defer_with_reason"
