"""Persist observable fanout lifecycle events, without prompts, outputs or hidden reasoning."""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel

from app.db import get_connection
from app.services.run_store import get_run

Stage = Literal["queued", "running", "succeeded", "failed", "blocked", "fanout_complete", "cancelled", "timeout", "discussion_started", "discussion_complete"]


class AgentActivity(BaseModel):
    id: int
    run_id: str
    provider_id: str | None
    model: str | None
    stage: Stage
    created_at: datetime
    latency_ms: int | None
    detail: str | None
    phase: str | None = None
    round_index: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None


class AgentActivityResponse(BaseModel):
    events: list[AgentActivity]


def record_activity(run_id: str, stage: Stage, provider_id: str | None = None,
                    model: str | None = None, latency_ms: int | None = None, detail: str | None = None,
                    phase: str | None = None, round_index: int | None = None,
                    input_tokens: int | None = None, output_tokens: int | None = None,
                    estimated_cost_usd: float | None = None) -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO agent_activity(run_id,provider_id,model,stage,created_at,latency_ms,detail,phase,round_index,input_tokens,output_tokens,estimated_cost_usd) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, provider_id, model, stage, datetime.now(timezone.utc).isoformat(), latency_ms, detail, phase, round_index, input_tokens, output_tokens, estimated_cost_usd),
        )
        conn.commit()


def get_activity(run_id: str) -> AgentActivityResponse:
    get_run(run_id)
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM (SELECT * FROM agent_activity WHERE run_id=? ORDER BY id DESC LIMIT 500) ORDER BY id", (run_id,)).fetchall()
    return AgentActivityResponse(events=[AgentActivity.model_validate(dict(r)) for r in rows])
