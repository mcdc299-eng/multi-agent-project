"""Conversation-level history export and transactional deletion."""
from __future__ import annotations

from fastapi import HTTPException

from app.db import get_connection
from app.services.execution_control import deletion_guard

# Each table stores records scoped to a run, not the global model registry.
_RUN_DEPENDENTS = (
    "implementation_tasks", "artifacts", "provider_runs", "decision_records",
    "agent_activity", "deliberation_messages", "run_execution_state",
)

_MODEL_LABELS = {
    "mock_chatgpt": "Mock ChatGPT", "mock_generalist": "Mock ChatGPT",
    "mock_claude": "Mock Claude", "mock_critic": "Mock Claude",
    "mock_gemini": "Mock Gemini", "mock_recommender": "Mock Gemini",
    "mock_architect": "Mock architect", "mock_dev_critic": "Mock code review",
    "mock_implementer": "Mock implementation",
    "openai_responses": "OpenAI", "anthropic_messages": "Anthropic Claude",
}


def _conversation_runs(conn, conversation_id: str):
    # A recursive walk also retains legacy descendants whose conversation_id was
    # populated incorrectly during a migration. Normal descendants share the root ID.
    rows = conn.execute("""
        WITH RECURSIVE members(id) AS (
            SELECT id FROM runs WHERE conversation_id = ?
            UNION
            SELECT runs.id FROM runs JOIN members ON runs.parent_run_id = members.id
            WHERE runs.conversation_id IS NULL OR runs.conversation_id = ''
               OR runs.conversation_id = runs.id OR runs.conversation_id = ?
        )
        SELECT runs.* FROM runs JOIN members ON runs.id = members.id
        ORDER BY runs.created_at, runs.rowid
    """, (conversation_id, conversation_id)).fetchall()
    if not rows:
        raise HTTPException(404, "Conversation not found.")
    return rows


def delete_conversation(conversation_id: str) -> dict[str, bool]:
    # Serialize scope registration and cancellation persistence against the
    # database transaction; never delete a room while any of its turns is active.
    with deletion_guard() as active, get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        runs = _conversation_runs(conn, conversation_id)
        ids = {row["id"] for row in runs}
        if ids.intersection(active):
            raise HTTPException(409, "Stop active work before deleting this conversation.")
        # A temporary table avoids SQLite parameter limits on lengthy threads.
        conn.execute("CREATE TEMP TABLE delete_conversation_runs (id TEXT PRIMARY KEY)")
        conn.executemany("INSERT INTO delete_conversation_runs VALUES (?)", ((rid,) for rid in ids))
        for table in _RUN_DEPENDENTS:
            conn.execute(f"DELETE FROM {table} WHERE run_id IN (SELECT id FROM delete_conversation_runs)")
        conn.execute("DELETE FROM runs WHERE id IN (SELECT id FROM delete_conversation_runs)")
        conn.commit()
    return {"deleted": True}


def _model_label(row) -> str:
    provider = row["provider_id"]
    model = row["model"]
    label = _MODEL_LABELS.get(provider)
    if model and not provider.startswith("mock_"):
        label = model if not label else f"{label} ({model})"
    # Avoid presenting database/internal provider IDs for unknown adapters.
    return " ".join((label or model or "Model").split())


def _append_response(lines: list[str], title: str, row) -> None:
    lines.extend([f"### {title}: {_model_label(row)}", ""])
    if row["status"] in ("success", "ok") and row["output"]:
        lines.extend([row["output"], ""])
    else:
        status = row["status"]
        # Don't expose internal adapter errors, request bodies or reasoning traces.
        public_status = status if status in {"error", "failed", "timeout", "cancelled", "blocked"} else "unavailable"
        lines.extend([f"_No saved response ({public_status})._", ""])


def export_conversation_markdown(conversation_id: str) -> str:
    # Read a consistent snapshot of every turn and its public model outputs.
    with get_connection() as conn:
        conn.execute("BEGIN")
        runs = _conversation_runs(conn, conversation_id)
        lines = ["# Conversation", ""]
        for index, run in enumerate(runs, 1):
            rid = run["id"]
            lines.extend([f"## Turn {index}", "", "### User", "", run["raw_ask"], ""])
            replies = conn.execute(
                "SELECT * FROM provider_runs WHERE run_id = ? ORDER BY created_at, rowid", (rid,)
            ).fetchall()
            messages = conn.execute(
                "SELECT * FROM deliberation_messages WHERE run_id = ? ORDER BY created_at, id", (rid,)
            ).fetchall()
            legacy_synthesis = conn.execute("""
                SELECT content_markdown, created_at FROM artifacts
                WHERE run_id = ? AND artifact_type = 'synthesis_summary'
                ORDER BY created_at, rowid
            """, (rid,)).fetchall()
            # Merge chronologically: later discussion may follow a synthesis,
            # rather than grouping all stages into an artificial order.
            entries = [(r["created_at"], 0, "answer", r) for r in replies]
            entries += [(r["created_at"], 1, r["phase"], r) for r in messages]
            entries += [(r["created_at"], 2, "legacy", r) for r in legacy_synthesis]
            for _, _, phase, row in sorted(entries, key=lambda entry: entry[:2]):
                if phase == "answer":
                    _append_response(lines, "Independent reply", row)
                elif phase == "peer_review":
                    _append_response(lines, f"Discussion message {row['round_index']}", row)
                elif phase == "synthesis":
                    _append_response(lines, "Synthesis", row)
                elif phase == "legacy":
                    body = row["content_markdown"].split("\n## Provider runs (technical)", 1)[0].strip()
                    lines.extend(["### Extractive synthesis (legacy)", "", body, ""])
        return "\n".join(lines).rstrip() + "\n"
