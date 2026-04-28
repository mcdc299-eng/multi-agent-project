"""Lightweight conversation threading: follow-up runs, bounded context for fanout."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.conversation_context import build_conversation_context, build_fanout_user_prompt


def test_follow_up_creates_child_with_parent_and_shared_conversation(client: TestClient) -> None:
    r1 = client.post(
        "/runs",
        json={
            "raw_ask": "best laptops under $2000",
            "run_type": "research",
            "sensitivity": "project-related",
        },
    )
    assert r1.status_code == 200
    parent = r1.json()
    pid = parent["id"]
    assert parent.get("conversation_id") == pid
    assert parent.get("parent_run_id") in (None, "")

    r2 = client.post(
        f"/runs/{pid}/follow-up",
        json={"message": "I mostly code and travel; which should I pick?"},
    )
    assert r2.status_code == 200
    child = r2.json()
    assert child["parent_run_id"] == pid
    assert child["conversation_id"] == pid
    assert child["raw_ask"] == "I mostly code and travel; which should I pick?"
    assert child["run_type"] == "research"
    assert child["sensitivity"] == "project-related"


def test_follow_up_inherits_parent_type_when_omitted(client: TestClient) -> None:
    p = client.post(
        "/runs",
        json={
            "raw_ask": "Plan a migration",
            "run_type": "implementation",
            "sensitivity": "shareable",
        },
    ).json()
    c = client.post(
        f"/runs/{p['id']}/follow-up",
        json={"message": "Step two?"},
    ).json()
    assert c["run_type"] == "implementation"
    assert c["sensitivity"] == "shareable"


def test_conversation_thread_lists_turns_in_order(client: TestClient) -> None:
    p = client.post(
        "/runs",
        json={"raw_ask": "first message", "run_type": "research", "sensitivity": "project-related"},
    ).json()
    c = client.post(f"/runs/{p['id']}/follow-up", json={"message": "second message"}).json()
    th = client.get(f"/runs/{c['id']}/conversation-thread")
    assert th.status_code == 200
    turns = th.json()["turns"]
    assert len(turns) == 2
    assert turns[0]["run"]["raw_ask"] == "first message"
    assert turns[1]["run"]["raw_ask"] == "second message"


def test_build_conversation_context_excludes_reframed_block(client: TestClient) -> None:
    p = client.post(
        "/runs",
        json={
            "raw_ask": "best laptops under $2000",
            "run_type": "decision",
            "sensitivity": "project-related",
        },
    ).json()
    client.post(f"/runs/{p['id']}/reframe")
    client.post(
        f"/runs/{p['id']}/fanout",
        json={
            "selected_providers": ["mock_generalist"],
            "provider_roles": {"mock_generalist": "researcher"},
        },
    )
    c = client.post(
        f"/runs/{p['id']}/follow-up",
        json={"message": "I mostly code and travel."},
    ).json()
    ctx = build_conversation_context(c["id"], max_turns=3)
    assert "Run Type:" not in ctx
    assert "Sensitivity:" not in ctx
    assert "Raw Ask:" not in ctx
    assert "Reframe this ask" not in ctx
    assert "best laptops" in ctx.lower() or "laptop" in ctx.lower()


def test_fanout_prompt_for_follow_up_includes_prior_user_message(client: TestClient) -> None:
    p = client.post(
        "/runs",
        json={
            "raw_ask": "best laptops under $2000",
            "run_type": "research",
            "sensitivity": "project-related",
        },
    ).json()
    c = client.post(
        f"/runs/{p['id']}/follow-up",
        json={"message": "I mostly code and travel; which should I pick?"},
    ).json()
    prompt = build_fanout_user_prompt(c["id"], c["raw_ask"])
    assert "Conversation so far:" in prompt
    assert "Current user message:" in prompt
    assert "laptop" in prompt.lower() or "2000" in prompt
    assert "code" in prompt.lower()
    assert "travel" in prompt.lower()


def test_follow_up_mock_output_reflects_travel_and_coding(client: TestClient) -> None:
    p = client.post(
        "/runs",
        json={
            "raw_ask": "best laptops under $2000",
            "run_type": "research",
            "sensitivity": "project-related",
        },
    ).json()
    client.post(f"/runs/{p['id']}/reframe")
    c = client.post(
        f"/runs/{p['id']}/follow-up",
        json={"message": "I mostly code and travel; which should I pick?"},
    ).json()
    client.post(f"/runs/{c['id']}/reframe")
    fan = client.post(
        f"/runs/{c['id']}/fanout",
        json={
            "selected_providers": ["mock_generalist"],
            "provider_roles": {"mock_generalist": "researcher"},
        },
    )
    assert fan.status_code == 200
    out = (fan.json()["provider_runs"][0].get("output") or "").lower()
    assert "travel" in out
    assert "code" in out
