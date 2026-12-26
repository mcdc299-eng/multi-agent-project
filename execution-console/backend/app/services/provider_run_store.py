from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException

from app.db import get_connection
from app.models import ProviderRole, ProviderRunRecord
from app.services.run_store import get_run, lock_existing_run


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_provider_run(row) -> ProviderRunRecord:
    data = dict(row)
    return ProviderRunRecord.model_validate(data)


def save_provider_run(
    run_id: str,
    provider_id: str,
    provider_role: ProviderRole,
    model: str | None,
    status: str,
    output: str | None,
    error: str | None,
    latency_ms: int | None,
    estimated_cost_usd: float | None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> ProviderRunRecord:
    pr_id = str(uuid4())
    created_at = _now_iso()
    with get_connection() as conn:
        lock_existing_run(conn, run_id)
        conn.execute(
            """
            INSERT INTO provider_runs (
                id, run_id, provider_id, provider_role, model, status,
                output, error, latency_ms, estimated_cost_usd, input_tokens, output_tokens, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pr_id,
                run_id,
                provider_id,
                provider_role,
                model,
                status,
                output,
                error,
                latency_ms,
                estimated_cost_usd,
                input_tokens,
                output_tokens,
                created_at,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM provider_runs WHERE id = ?", (pr_id,)).fetchone()
    return _row_to_provider_run(row)


def list_provider_runs(run_id: str) -> list[ProviderRunRecord]:
    get_run(run_id)
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM provider_runs
            WHERE run_id = ?
            ORDER BY created_at ASC
            """,
            (run_id,),
        ).fetchall()
    return [_row_to_provider_run(row) for row in rows]


def get_provider_run(run_id: str, provider_run_id: str) -> ProviderRunRecord:
    get_run(run_id)
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM provider_runs WHERE id = ? AND run_id = ?",
            (provider_run_id, run_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Provider run not found")
    return _row_to_provider_run(row)
