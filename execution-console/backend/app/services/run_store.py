from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException

from app.db import get_connection
from app.models import (
    ArtifactRecord,
    ArtifactType,
    CompletionStatus,
    CompressRunResponse,
    ConversationThreadResponse,
    ConversationTurnBundle,
    ExportJsonResponse,
    ExportMarkdownResponse,
    ImplementationTarget,
    RunRecord,
    RunType,
    Sensitivity,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_run(row) -> RunRecord:
    data = dict(row)
    if data.get("completion_status") is None:
        data["completion_status"] = "open"
    return RunRecord.model_validate(data)


def _row_to_artifact(row) -> ArtifactRecord:
    return ArtifactRecord.model_validate(dict(row))


def create_run(raw_ask: str, run_type: RunType, sensitivity: Sensitivity) -> RunRecord:
    now = _now_iso()
    run_id = str(uuid4())
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO runs (
                id, raw_ask, run_type, sensitivity, created_at, updated_at, completion_status,
                parent_run_id, conversation_id
            ) VALUES (?, ?, ?, ?, ?, ?, 'open', NULL, ?)
            """,
            (run_id, raw_ask, run_type, sensitivity, now, now, run_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return _row_to_run(row)


def create_follow_up_run(
    parent_id: str,
    message: str,
    run_type: RunType | None,
    sensitivity: Sensitivity | None,
) -> RunRecord:
    now = _now_iso()
    run_id = str(uuid4())
    with get_connection() as conn:
        parent = lock_existing_run(conn, parent_id)
        conv_id = parent.conversation_id or parent.id
        rt: RunType = run_type or parent.run_type
        sens: Sensitivity = sensitivity or parent.sensitivity
        if parent.conversation_id is None:
            conn.execute(
                "UPDATE runs SET conversation_id = ?, updated_at = ? WHERE id = ?",
                (parent.id, now, parent.id),
            )
        conn.execute(
            """
            INSERT INTO runs (
                id, raw_ask, run_type, sensitivity, created_at, updated_at, completion_status,
                parent_run_id, conversation_id
            ) VALUES (?, ?, ?, ?, ?, ?, 'open', ?, ?)
            """,
            (run_id, message, rt, sens, now, now, parent_id, conv_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return _row_to_run(row)


def list_conversation_turns(run_id: str) -> list[RunRecord]:
    run = get_run(run_id)
    cid = run.conversation_id
    if not cid:
        return [run]
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM runs WHERE conversation_id = ? ORDER BY created_at ASC",
            (cid,),
        ).fetchall()
    return [_row_to_run(row) for row in rows]


def list_prior_runs_in_conversation(current: RunRecord, limit: int) -> list[RunRecord]:
    """Linear thread: walk parent_run_id so ordering does not depend on timestamp string compare."""
    if limit <= 0:
        return []
    out: list[RunRecord] = []
    rid = current.parent_run_id
    while rid and len(out) < limit:
        p = get_run(rid)
        out.append(p)
        rid = p.parent_run_id
    return list(reversed(out))


def get_conversation_thread(run_id: str) -> ConversationThreadResponse:
    from app.services.provider_run_store import list_provider_runs

    turns = list_conversation_turns(run_id)
    bundles = [
        ConversationTurnBundle(run=r, provider_runs=list_provider_runs(r.id)) for r in turns
    ]
    return ConversationThreadResponse(turns=bundles)


def lock_existing_run(conn, run_id: str) -> RunRecord:
    """Begin a write transaction and validate the parent before dependent writes."""
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Run not found")
    return _row_to_run(row)


def get_run(run_id: str) -> RunRecord:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Run not found")
    return _row_to_run(row)


def list_runs() -> list[RunRecord]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM runs ORDER BY created_at DESC").fetchall()
    return [_row_to_run(row) for row in rows]


def update_run_reframe(run_id: str, reframed_prompt: str) -> None:
    get_run(run_id)
    with get_connection() as conn:
        conn.execute(
            "UPDATE runs SET reframed_prompt = ?, updated_at = ? WHERE id = ?",
            (reframed_prompt, _now_iso(), run_id),
        )
        conn.commit()


def update_run_compression(run_id: str, payload: CompressRunResponse) -> None:
    get_run(run_id)
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE runs
            SET compressed_output_type = ?,
                compression_summary = ?,
                best_next_action = ?,
                success_signal = ?,
                stop_condition = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                payload.compressed_output_type,
                payload.summary,
                payload.best_next_action,
                payload.success_signal,
                payload.stop_condition,
                _now_iso(),
                run_id,
            ),
        )
        conn.commit()


def save_implementation_task(
    run_id: str, target: ImplementationTarget, implementation_prompt: str
) -> None:
    with get_connection() as conn:
        lock_existing_run(conn, run_id)
        conn.execute(
            """
            INSERT INTO implementation_tasks (id, run_id, target, implementation_prompt, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (str(uuid4()), run_id, target, implementation_prompt, _now_iso()),
        )
        conn.commit()


def update_run_completion(run_id: str, status: CompletionStatus, completed_at_iso: str) -> None:
    get_run(run_id)
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE runs
            SET completion_status = ?, completed_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (status, completed_at_iso, _now_iso(), run_id),
        )
        conn.commit()


def implementation_tasks_exist(run_id: str) -> bool:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM implementation_tasks WHERE run_id = ? LIMIT 1",
            (run_id,),
        ).fetchone()
    return row is not None


def create_artifact(
    run_id: str, artifact_type: ArtifactType, title: str, content_markdown: str
) -> ArtifactRecord:
    artifact_id = str(uuid4())
    created_at = _now_iso()
    with get_connection() as conn:
        lock_existing_run(conn, run_id)
        conn.execute(
            """
            INSERT INTO artifacts (id, run_id, artifact_type, title, content_markdown, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (artifact_id, run_id, artifact_type, title, content_markdown, created_at),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM artifacts WHERE id = ?", (artifact_id,)).fetchone()
    return _row_to_artifact(row)


def list_artifacts(run_id: str) -> list[ArtifactRecord]:
    get_run(run_id)
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM artifacts WHERE run_id = ? ORDER BY created_at ASC", (run_id,)
        ).fetchall()
    return [_row_to_artifact(row) for row in rows]


def _list_implementation_tasks(run_id: str) -> list[dict[str, str]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, target, implementation_prompt, created_at
            FROM implementation_tasks
            WHERE run_id = ?
            ORDER BY created_at ASC
            """,
            (run_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def export_run_markdown(run_id: str) -> ExportMarkdownResponse:
    from app.services.decision_store import list_decision_records
    from app.services.provider_run_store import list_provider_runs

    run = get_run(run_id)
    tasks = _list_implementation_tasks(run_id)
    artifacts = list_artifacts(run_id)
    decision_records = list_decision_records(run_id)
    provider_runs = list_provider_runs(run_id)
    non_synthesis = [a for a in artifacts if a.artifact_type != "synthesis_summary"]
    synthesis_only = [a for a in artifacts if a.artifact_type == "synthesis_summary"]

    content = [
        f"# Run Export: {run.id}",
        "",
        "## Completion",
        f"- Status: {run.completion_status}",
        f"- Completed at: {run.completed_at.isoformat() if run.completed_at else '_Not completed_'}",
        "",
        "## Inputs",
        f"- Raw ask: {run.raw_ask}",
        f"- Run type: {run.run_type}",
        f"- Sensitivity: {run.sensitivity}",
        "",
        "## Reframed Prompt",
        run.reframed_prompt or "_Not generated_",
        "",
        "## Compression",
        f"- Output type: {run.compressed_output_type or '_Not generated_'}",
        f"- Summary: {run.compression_summary or '_Not generated_'}",
        f"- Best next action: {run.best_next_action or '_Not generated_'}",
        f"- Success signal: {run.success_signal or '_Not generated_'}",
        f"- Stop condition: {run.stop_condition or '_Not generated_'}",
        "",
        "## Implementation Tasks",
    ]
    if tasks:
        for task in tasks:
            content.append(f"### Target: {task['target']}")
            content.append(task["implementation_prompt"])
            content.append("")
    else:
        content.append("_No implementation tasks saved_")
        content.append("")

    content.append("## Artifacts")
    if non_synthesis:
        for artifact in non_synthesis:
            content.append(f"### {artifact.artifact_type}: {artifact.title}")
            content.append(artifact.content_markdown)
            content.append("")
    else:
        content.append("_No general artifacts saved_")
        content.append("")

    content.append("## Provider Runs")
    if provider_runs:
        for pr in provider_runs:
            content.append(f"### {pr.provider_id} ({pr.provider_role}) — {pr.status}")
            content.append(f"- id: `{pr.id}`")
            content.append(f"- model: {pr.model or '_none_'}")
            if pr.latency_ms is not None:
                content.append(f"- latency_ms: {pr.latency_ms}")
            if pr.estimated_cost_usd is not None:
                content.append(f"- estimated_cost_usd: {pr.estimated_cost_usd}")
            if pr.output:
                content.append("")
                content.append(pr.output)
            if pr.error:
                content.append("")
                content.append(f"_Error:_ {pr.error}")
            content.append("")
    else:
        content.append("_No provider runs saved_")
        content.append("")

    content.append("## Synthesis artifacts")
    if synthesis_only:
        for artifact in synthesis_only:
            content.append(f"### {artifact.title}")
            content.append(artifact.content_markdown)
            content.append("")
    else:
        content.append("_No synthesis artifacts saved_")

    content.append("")
    content.append("## Decision Records")
    if decision_records:
        for dr in decision_records:
            content.append(f"### {dr.compressed_output_type} ({dr.id})")
            content.append(f"- **Reason:** {dr.reason}")
            content.append(f"- **Confidence:** {dr.confidence}")
            content.append(f"- **Next action:** {dr.next_action}")
            if dr.decision:
                content.append(f"- **Decision:** {dr.decision}")
            if dr.chosen_option:
                content.append(f"- **Chosen option:** {dr.chosen_option}")
            if dr.alternatives_rejected:
                content.append(f"- **Alternatives rejected:** {dr.alternatives_rejected}")
            if dr.risks:
                content.append(f"- **Risks:** {dr.risks}")
            if dr.success_signal:
                content.append(f"- **Success signal:** {dr.success_signal}")
            if dr.stop_condition:
                content.append(f"- **Stop condition:** {dr.stop_condition}")
            content.append("")
    else:
        content.append("_No decision records saved_")
        content.append("")

    return ExportMarkdownResponse(run_id=run_id, content_markdown="\n".join(content))


def export_run_json(run_id: str) -> ExportJsonResponse:
    from app.services.decision_store import list_decision_records
    from app.services.provider_run_store import list_provider_runs

    run = get_run(run_id)
    tasks = _list_implementation_tasks(run_id)
    artifacts = [artifact.model_dump(mode="json") for artifact in list_artifacts(run_id)]
    provider_runs = [pr.model_dump(mode="json") for pr in list_provider_runs(run_id)]
    decision_records = [dr.model_dump(mode="json") for dr in list_decision_records(run_id)]
    content = {
        "run": run.model_dump(mode="json"),
        "implementation_tasks": tasks,
        "artifacts": artifacts,
        "provider_runs": provider_runs,
        "decision_records": decision_records,
    }
    return ExportJsonResponse(run_id=run_id, content=content)
