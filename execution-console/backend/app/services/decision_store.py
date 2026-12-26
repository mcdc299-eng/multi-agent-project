from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException

from app.db import get_connection
from app.models import (
    CompleteRunRequest,
    CompleteRunResponse,
    CompressedOutputType,
    CompletionStatus,
    CreateDecisionRecordRequest,
    DecisionRecord,
    RunReviewResponse,
)
from app.services.provider_run_store import list_provider_runs
from app.services.run_store import (
    create_artifact,
    get_run,
    implementation_tasks_exist,
    list_artifacts,
    lock_existing_run,
    update_run_completion,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_decision_record(row) -> DecisionRecord:
    return DecisionRecord.model_validate(dict(row))


def create_decision_record(run_id: str, request: CreateDecisionRecordRequest) -> DecisionRecord:
    record_id = str(uuid4())
    created_at = _now_iso()
    with get_connection() as conn:
        lock_existing_run(conn, run_id)
        conn.execute(
            """
            INSERT INTO decision_records (
                id, run_id, compressed_output_type, decision, chosen_option, reason,
                alternatives_rejected, risks, confidence, next_action, success_signal,
                stop_condition, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record_id,
                run_id,
                request.compressed_output_type,
                request.decision,
                request.chosen_option,
                request.reason,
                request.alternatives_rejected,
                request.risks,
                request.confidence,
                request.next_action,
                request.success_signal,
                request.stop_condition,
                created_at,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM decision_records WHERE id = ?", (record_id,)
        ).fetchone()
    return _row_to_decision_record(row)


def list_decision_records(run_id: str) -> list[DecisionRecord]:
    get_run(run_id)
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM decision_records
            WHERE run_id = ?
            ORDER BY created_at ASC
            """,
            (run_id,),
        ).fetchall()
    return [_row_to_decision_record(row) for row in rows]


def _decision_record_markdown(dr: DecisionRecord) -> str:
    lines = [
        "# Decision record",
        "",
        f"**Compressed output type:** `{dr.compressed_output_type}`",
    ]
    if dr.decision:
        lines.extend(["", "**Decision:**", dr.decision])
    if dr.chosen_option:
        lines.extend(["", "**Chosen option:**", dr.chosen_option])
    lines.extend(["", "**Reason:**", dr.reason])
    if dr.alternatives_rejected:
        lines.extend(["", "**Alternatives rejected:**", dr.alternatives_rejected])
    if dr.risks:
        lines.extend(["", "**Risks:**", dr.risks])
    lines.extend(["", "**Confidence:**", dr.confidence, "", "**Next action:**", dr.next_action])
    if dr.success_signal:
        lines.extend(["", "**Success signal:**", dr.success_signal])
    if dr.stop_condition:
        lines.extend(["", "**Stop condition:**", dr.stop_condition])
    return "\n".join(lines)


def complete_run(run_id: str, request: CompleteRunRequest) -> CompleteRunResponse:
    run = get_run(run_id)
    if run.completion_status in ("completed", "deferred"):
        raise HTTPException(
            status_code=409,
            detail=(
                f"Run {run_id} is already closed with completion_status={run.completion_status!r} "
                "and cannot be completed again."
            ),
        )
    dr = create_decision_record(run_id, request.decision_record)
    completed_at = _now_iso()
    status: CompletionStatus = (
        "deferred"
        if request.decision_record.compressed_output_type == "defer_with_reason"
        else "completed"
    )
    update_run_completion(run_id, status, completed_at)
    body = _decision_record_markdown(dr)
    artifact = create_artifact(
        run_id=run_id,
        artifact_type="decision_record",
        title=f"Decision record ({dr.compressed_output_type})",
        content_markdown=body,
    )
    run = get_run(run_id)
    return CompleteRunResponse(
        run=run,
        decision_record=dr,
        created_artifact_id=artifact.id,
    )


def _recommended_completion_type(
    run,
    artifacts: list,
    provider_runs: list,
    run_id: str,
) -> CompressedOutputType:
    if run.compressed_output_type:
        return run.compressed_output_type
    if implementation_tasks_exist(run_id):
        return "implementation_task"
    if any(a.artifact_type == "synthesis_summary" for a in artifacts):
        return "artifact"
    if provider_runs:
        return "artifact"
    return "defer_with_reason"


def _missing_items(
    run,
    provider_runs: list,
    artifacts: list,
    decision_records: list,
    recommended: CompressedOutputType,
    run_id: str,
) -> list[str]:
    missing: list[str] = []
    if not run.reframed_prompt:
        missing.append("reframed_prompt")
    if not run.compressed_output_type:
        missing.append("compression")
    if not provider_runs:
        missing.append("provider_runs")
    if not any(a.artifact_type == "synthesis_summary" for a in artifacts):
        missing.append("synthesis")
    if recommended == "implementation_task" and not implementation_tasks_exist(run_id):
        missing.append("implementation_task")
    if not decision_records:
        missing.append("decision_record")
    return missing


def get_run_review(run_id: str) -> RunReviewResponse:
    run = get_run(run_id)
    provider_runs = list_provider_runs(run_id)
    artifacts = list_artifacts(run_id)
    decision_records = list_decision_records(run_id)
    recommended = _recommended_completion_type(run, artifacts, provider_runs, run_id)
    missing = _missing_items(
        run, provider_runs, artifacts, decision_records, recommended, run_id
    )
    return RunReviewResponse(
        run=run,
        provider_runs=provider_runs,
        artifacts=artifacts,
        decision_records=decision_records,
        recommended_completion_type=recommended,
        missing_items=missing,
        can_complete=True,
    )
