"""Run review, decision records, and completion (Slice 8)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _create_run(client: TestClient) -> str:
    r = client.post(
        "/runs",
        json={
            "raw_ask": "Exercise decision records and run completion flow.",
            "run_type": "implementation",
            "sensitivity": "project-related",
        },
    )
    assert r.status_code == 200
    return r.json()["id"]


def test_review_recommends_defer_when_empty_run(client: TestClient) -> None:
    rid = _create_run(client)
    rev = client.get(f"/runs/{rid}/review")
    assert rev.status_code == 200
    body = rev.json()
    assert body["recommended_completion_type"] == "defer_with_reason"
    assert "reframed_prompt" in body["missing_items"]
    assert "compression" in body["missing_items"]
    assert "provider_runs" in body["missing_items"]
    assert "decision_record" in body["missing_items"]
    assert body["can_complete"] is True
    assert body["run"]["completion_status"] == "open"


def test_create_and_list_decision_records(client: TestClient) -> None:
    rid = _create_run(client)
    cr = client.post(
        f"/runs/{rid}/decision-records",
        json={
            "compressed_output_type": "experiment",
            "reason": "Test reason for experiment path.",
            "confidence": "medium",
            "next_action": "Run the experiment",
        },
    )
    assert cr.status_code == 200
    assert cr.json()["run_id"] == rid
    assert cr.json()["compressed_output_type"] == "experiment"

    lst = client.get(f"/runs/{rid}/decision-records")
    assert lst.status_code == 200
    assert len(lst.json()) == 1


def test_complete_run_sets_completed_and_creates_artifact(client: TestClient) -> None:
    rid = _create_run(client)
    client.post(f"/runs/{rid}/reframe")
    done = client.post(
        f"/runs/{rid}/complete",
        json={
            "decision_record": {
                "compressed_output_type": "implementation_task",
                "reason": "Ship the handoff prompt.",
                "confidence": "high",
                "next_action": "Open Cursor and apply patch",
                "decision": "Proceed with implementation",
                "chosen_option": "Cursor",
            }
        },
    )
    assert done.status_code == 200
    out = done.json()
    assert out["run"]["completion_status"] == "completed"
    assert out["run"]["completed_at"] is not None
    assert out["decision_record"]["compressed_output_type"] == "implementation_task"
    aid = out["created_artifact_id"]
    arts = client.get(f"/runs/{rid}/artifacts")
    assert any(a["id"] == aid and a["artifact_type"] == "decision_record" for a in arts.json())


def test_complete_same_run_second_time_returns_409(client: TestClient) -> None:
    rid = _create_run(client)
    first = client.post(
        f"/runs/{rid}/complete",
        json={
            "decision_record": {
                "compressed_output_type": "decision",
                "reason": "Initial close",
                "confidence": "high",
                "next_action": "Track outcomes",
            }
        },
    )
    assert first.status_code == 200

    second = client.post(
        f"/runs/{rid}/complete",
        json={
            "decision_record": {
                "compressed_output_type": "artifact",
                "reason": "Should fail",
                "confidence": "low",
                "next_action": "N/A",
            }
        },
    )
    assert second.status_code == 409
    assert "already closed" in second.json().get("detail", "")


def test_complete_defer_sets_deferred(client: TestClient) -> None:
    rid = _create_run(client)
    done = client.post(
        f"/runs/{rid}/complete",
        json={
            "decision_record": {
                "compressed_output_type": "defer_with_reason",
                "reason": "Need more data before acting.",
                "confidence": "low",
                "next_action": "Gather requirements",
            }
        },
    )
    assert done.status_code == 200
    assert done.json()["run"]["completion_status"] == "deferred"


def test_complete_deferred_run_again_returns_409(client: TestClient) -> None:
    rid = _create_run(client)
    first = client.post(
        f"/runs/{rid}/complete",
        json={
            "decision_record": {
                "compressed_output_type": "defer_with_reason",
                "reason": "Need more info",
                "confidence": "low",
                "next_action": "Wait",
            }
        },
    )
    assert first.status_code == 200
    assert first.json()["run"]["completion_status"] == "deferred"

    second = client.post(
        f"/runs/{rid}/complete",
        json={
            "decision_record": {
                "compressed_output_type": "decision",
                "reason": "Should fail after defer",
                "confidence": "low",
                "next_action": "N/A",
            }
        },
    )
    assert second.status_code == 409
    assert "completion_status='deferred'" in second.json().get("detail", "")


def test_export_includes_decision_records_and_completion(client: TestClient) -> None:
    rid = _create_run(client)
    client.post(
        f"/runs/{rid}/complete",
        json={
            "decision_record": {
                "compressed_output_type": "artifact",
                "reason": "Document the outcome.",
                "confidence": "high",
                "next_action": "Archive",
            }
        },
    )
    md = client.get(f"/runs/{rid}/export/markdown")
    assert md.status_code == 200
    text = md.json()["content_markdown"]
    assert "## Completion" in text
    assert "completed" in text.lower() or "Status:" in text
    assert "## Decision Records" in text
    assert "Document the outcome" in text

    js = client.get(f"/runs/{rid}/export/json")
    assert js.status_code == 200
    content = js.json()["content"]
    assert "decision_records" in content
    assert len(content["decision_records"]) >= 1
    assert content["run"]["completion_status"] == "completed"


def test_review_after_compression_uses_that_type(client: TestClient) -> None:
    rid = _create_run(client)
    client.post(f"/runs/{rid}/reframe")
    client.post(f"/runs/{rid}/compress")
    rev = client.get(f"/runs/{rid}/review")
    assert rev.status_code == 200
    assert rev.json()["recommended_completion_type"] == "implementation_task"


def test_invalid_run_returns_404(client: TestClient) -> None:
    assert client.get("/runs/00000000-0000-0000-0000-000000000000/review").status_code == 404
    assert (
        client.post(
            "/runs/00000000-0000-0000-0000-000000000000/complete",
            json={
                "decision_record": {
                    "compressed_output_type": "decision",
                    "reason": "x",
                    "confidence": "c",
                    "next_action": "y",
                }
            },
        ).status_code
        == 404
    )
