"""Local operational metrics, no prompts or model outputs."""
from __future__ import annotations

import httpx
from app.db import get_connection
from app.providers import local_provider
from app.providers.local_provider import LocalState, get_local_state
from app.services.execution_control import active_count


async def monitor() -> dict:
    storage_ok = True
    providers = []
    try:
        with get_connection() as conn:
            rows = conn.execute("""
                WITH calls AS (
                    SELECT provider_id,status,latency_ms,input_tokens,output_tokens,estimated_cost_usd FROM provider_runs
                    UNION ALL
                    SELECT provider_id,status,latency_ms,input_tokens,output_tokens,estimated_cost_usd FROM deliberation_messages
                )
                SELECT provider_id, COUNT(*) AS calls,
                       SUM(CASE WHEN status NOT IN ('success','ok') THEN 1 ELSE 0 END) AS failed,
                       AVG(latency_ms) AS mean_latency_ms,
                       SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
                       CASE WHEN COUNT(estimated_cost_usd)=COUNT(*) THEN SUM(estimated_cost_usd) ELSE NULL END AS estimated_cost_usd
                FROM calls GROUP BY provider_id ORDER BY provider_id
            """).fetchall()
            providers = [dict(row) for row in rows]
    except Exception:
        storage_ok = False
    try:
        state = get_local_state()
    except Exception:
        storage_ok = False
        state = LocalState()
    connected = False
    error = None
    try:
        body = await local_provider._request_json(state, "GET", "/api/tags" if state.backend=="ollama" else "/v1/models", total=3)
        if not isinstance(body.get("models" if state.backend=="ollama" else "data"), list):
            raise ValueError("Unexpected discovery reply")
        connected = True
    except (httpx.HTTPError, TimeoutError, ValueError):
        error = "Local runtime is not responding on the configured endpoint."
    return {"storage_ok": storage_ok, "local_runtime":{"connected":connected,"backend":state.backend,"base_url":state.base_url,"error":error},
            "providers":providers,"active_runs":active_count()}
