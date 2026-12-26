from __future__ import annotations

import asyncio
import threading

from app.db import get_connection
from app.services.execution_control import execution_scope


DEPENDENTS = (
    "implementation_tasks", "artifacts", "provider_runs", "decision_records",
    "agent_activity", "deliberation_messages", "run_execution_state",
)


def _new(client, text):
    response = client.post("/runs", json={
        "raw_ask": text, "run_type": "research", "sensitivity": "private",
    })
    assert response.status_code == 200
    return response.json()["id"]


def _follow(client, rid, text):
    response = client.post(f"/runs/{rid}/follow-up", json={"message": text})
    assert response.status_code == 200
    return response.json()["id"]


def _seed(client, rid, prefix):
    # Actual mock workflow saves initial replies, peer reviews, activity, control
    # state, and synthesis with the bounded ten-message discussion.
    body = {"selected_providers": ["mock_chatgpt", "mock_claude"],
            "synthesizer_provider_id": "mock_chatgpt", "mode": "discussion",
            "timeout_seconds": 10}
    assert client.post(f"/runs/{rid}/orchestrate", json=body).status_code == 200
    assert client.post(f"/runs/{rid}/orchestrate", json={**body, "action": "synthesize"}).status_code == 200
    assert client.post(f"/runs/{rid}/implementation-task", json={"target": "cursor"}).status_code == 200
    assert client.post(f"/runs/{rid}/decision-records", json={
        "compressed_output_type": "decision", "reason": "Synthetic reason",
        "confidence": "medium", "next_action": "Synthetic action",
    }).status_code == 200
    # Controlled outputs make ordering, model labels, and exclusion of raw
    # diagnostics unambiguous; all data is isolated in the test fixture DB.
    with get_connection() as conn:
        conn.execute("UPDATE provider_runs SET output=?, error='PRIVATE DEBUG ERROR' WHERE run_id=? AND provider_id='mock_chatgpt'",
                     (prefix + " independent reply", rid))
        conn.execute("UPDATE deliberation_messages SET output=? WHERE run_id=? AND phase='peer_review' AND provider_id='mock_chatgpt'",
                     (prefix + " discussion reply", rid))
        conn.execute("UPDATE deliberation_messages SET output=? WHERE run_id=? AND phase='synthesis'",
                     (prefix + " synthesis reply", rid))
        conn.execute("UPDATE agent_activity SET detail='INTERNAL ACTIVITY DATA' WHERE run_id=?", (rid,))
        conn.commit()


def test_export_all_turns_and_phases(client):
    root = _new(client, "First conversation question")
    child = _follow(client, root, "Second conversation question")
    other = _new(client, "Unrelated conversation question")
    _seed(client, root, "FIRST")
    _seed(client, child, "SECOND")
    with get_connection() as conn:
        # Include a genuine saved legacy synthesis artifact, but never its
        # internal provider ID appendix.
        conn.execute("""INSERT INTO artifacts (id,run_id,artifact_type,title,content_markdown,created_at)
            VALUES ('legacy-synthesis',?,'synthesis_summary','Legacy record',?,
                    '2099-01-01T00:00:00+00:00')""",
            (child, "Legacy text\n## Provider runs (technical)\nPRIVATE_PROVIDER_ID"))
        conn.commit()
    response = client.get(f"/conversations/{root}/export/markdown")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert response.headers["cache-control"] == "no-store"
    text = response.text
    ordered = ["First conversation question", "FIRST independent reply", "FIRST discussion reply",
               "FIRST synthesis reply", "Second conversation question", "SECOND independent reply",
               "SECOND discussion reply", "SECOND synthesis reply", "Legacy text"]
    assert [text.index(item) for item in ordered] == sorted(text.index(item) for item in ordered)
    assert "Mock ChatGPT" in text and "Mock Claude" in text
    assert "Discussion message 1" in text and "### Synthesis" in text
    for secret in (other, root, child, "Unrelated conversation question",
                   "PRIVATE DEBUG ERROR", "INTERNAL ACTIVITY DATA", "PRIVATE_PROVIDER_ID"):
        assert secret not in text
    assert client.get("/conversations/unknown/export/markdown").status_code == 404


def test_delete_entire_conversation_without_touching_others(client):
    root = _new(client, "Delete target question")
    child = _follow(client, root, "Delete target follow-up")
    other = _new(client, "Keep this independent question")
    for rid, marker in ((root, "ROOT"), (child, "CHILD"), (other, "OTHER")):
        _seed(client, rid, marker)
    with get_connection() as conn:
        expected = {table: conn.execute(f"SELECT COUNT(*) FROM {table} WHERE run_id=?", (other,)).fetchone()[0]
                    for table in DEPENDENTS}
    result = client.delete(f"/conversations/{root}")
    assert result.status_code == 200 and result.json() == {"deleted": True}
    assert client.get(f"/runs/{root}").status_code == 404
    assert client.get(f"/runs/{child}").status_code == 404
    assert client.get(f"/runs/{other}").status_code == 200
    assert client.get(f"/conversations/{root}/export/markdown").status_code == 404
    assert client.get(f"/conversations/{other}/export/markdown").status_code == 200
    with get_connection() as conn:
        for table in DEPENDENTS:
            assert expected[table] > 0
            assert conn.execute(f"SELECT COUNT(*) FROM {table} WHERE run_id IN (?,?)", (root, child)).fetchone()[0] == 0
            assert conn.execute(f"SELECT COUNT(*) FROM {table} WHERE run_id=?", (other,)).fetchone()[0] == expected[table]
    assert client.delete(f"/conversations/{root}").status_code == 404


def test_delete_refuses_active_descendant(client):
    root = _new(client, "Root question")
    child = _follow(client, root, "Active descendant question")
    active = threading.Event()
    release = threading.Event()

    async def hold():
        async with execution_scope(child):
            active.set()
            await asyncio.to_thread(release.wait, 5)

    worker = threading.Thread(target=lambda: asyncio.run(hold()))
    worker.start()
    try:
        assert active.wait(5)
        assert client.delete(f"/conversations/{root}").status_code == 409
        assert client.get(f"/runs/{root}").status_code == 200
        assert client.get(f"/runs/{child}").status_code == 200
    finally:
        release.set()
        worker.join(5)
    assert not worker.is_alive()
    assert client.delete(f"/conversations/{root}").json() == {"deleted": True}


def test_conversation_routes_use_existing_auth_gate(client, monkeypatch):
    rid = _new(client, "Protected question")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_ENABLED", "true")
    from passlib.context import CryptContext
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_USERNAME", "owner")
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH", CryptContext(schemes=["pbkdf2_sha256"]).hash("pw123"))
    monkeypatch.setenv("EXECUTION_CONSOLE_SESSION_SECRET", "test-session-secret")
    assert client.get(f"/conversations/{rid}/export/markdown").status_code == 401
    assert client.delete(f"/conversations/{rid}").status_code == 401
    assert client.post("/auth/login", json={"username": "owner", "password": "pw123"}).status_code == 200
    assert client.get(f"/conversations/{rid}/export/markdown").status_code == 200
    assert client.delete(f"/conversations/{rid}").status_code == 200


def test_export_preserves_actual_model_names_and_chronology(client):
    rid = _new(client, "Timing question")
    with get_connection() as conn:
        conn.execute("""INSERT INTO provider_runs (id,run_id,provider_id,provider_role,model,status,output,created_at)
            VALUES ('local-response',?,'local_opaque_id','generalist','qwen3:8b','success','Local answer','2026-12-26T00:00:00+00:00')""", (rid,))
        for phase, content, date in (
            ("synthesis", "Synthesis first", "2026-12-26T00:01:00+00:00"),
            ("peer_review", "Later peer discussion", "2026-12-26T00:02:00+00:00"),
        ):
            conn.execute("""INSERT INTO deliberation_messages
                (run_id,phase,round_index,provider_id,model,status,output,created_at)
                VALUES (?,?,1,'local_opaque_id','qwen3:8b','success',?,?)""",
                (rid, phase, content, date))
        conn.commit()
    export = client.get(f"/conversations/{rid}/export/markdown")
    assert export.status_code == 200
    text = export.text
    assert text.count("qwen3:8b") == 3
    assert text.index("Local answer") < text.index("Synthesis first") < text.index("Later peer discussion")
    assert "local_opaque_id" not in text


def test_delete_rolls_back_on_dependent_write_failure(client):
    import sqlite3
    import pytest
    from app.services.conversation_store import delete_conversation

    rid = _new(client, "Rollback target question")
    _seed(client, rid, "ROLLBACK")
    with get_connection() as conn:
        before = {table: conn.execute(f"SELECT COUNT(*) FROM {table} WHERE run_id=?", (rid,)).fetchone()[0]
                  for table in DEPENDENTS}
        # Force a failure after the earlier dependent DELETE statements.
        conn.execute("""CREATE TRIGGER refuse_decision_delete BEFORE DELETE ON decision_records
                      BEGIN SELECT RAISE(ABORT, 'simulated failure'); END""")
        conn.commit()
    with pytest.raises(sqlite3.IntegrityError):
        delete_conversation(rid)
    assert client.get(f"/runs/{rid}").status_code == 200
    with get_connection() as conn:
        for table, count in before.items():
            assert conn.execute(f"SELECT COUNT(*) FROM {table} WHERE run_id=?", (rid,)).fetchone()[0] == count
