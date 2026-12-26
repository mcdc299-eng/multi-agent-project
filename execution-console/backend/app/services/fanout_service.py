from __future__ import annotations

import asyncio
from fastapi import HTTPException

from app.models import FanoutRequest, FanoutResponse, ProviderRole
from app.providers.registry import get_provider, resolve_provider_id
from app.services.provider_policy import effective_sensitivity, evaluate_single_provider_policy
from app.services.provider_run_store import save_provider_run
from app.services.activity_store import record_activity
from app.services.execution_control import RunControl, activity_result_detail, bounded_call, execution_scope
from app.services.conversation_context import build_fanout_user_prompt
from app.services.run_store import get_run

_DEFAULT_ROLES: dict[str, ProviderRole] = {
    "mock_chatgpt": "researcher",
    "mock_claude": "critic",
    "mock_gemini": "synthesizer",
    "mock_generalist": "researcher",
    "mock_critic": "critic",
    "mock_recommender": "synthesizer",
    "mock_architect": "architect",
    "mock_dev_critic": "critic",
    "mock_implementer": "implementer",
    "mock_faulty": "critic",
    "openai_responses": "architect",
    "anthropic_messages": "implementer",
}


def _format_run_error(prefix: str, message: str | None) -> str:
    m = (message or "").strip()
    if not m:
        return f"{prefix}: (no detail)"
    if m.startswith(f"{prefix}:"):
        return m
    return f"{prefix}: {m}"


def _normalize_adapter_error(message: str | None) -> str:
    m = (message or "").strip()
    if not m:
        return _format_run_error("provider_error", "empty provider response")
    if m.startswith(
        (
            "external_provider_blocked:",
            "provider_disabled:",
            "provider_error:",
            "unknown_provider:",
        )
    ):
        return m
    return _format_run_error("provider_error", m)


async def execute_fanout(run_id: str, payload: FanoutRequest, control: RunControl | None = None,
                         *, semaphore: asyncio.Semaphore | None = None, on_result=None) -> FanoutResponse:
    if control is None:
        async with execution_scope(run_id) as owned:
            return await execute_fanout(run_id, payload, owned, semaphore=semaphore, on_result=on_result)
    run = get_run(run_id)
    sensitivity = effective_sensitivity(run)
    # Chat-first: bounded prior turns + current raw message. Reframes stay off the provider wire.
    prompt = build_fanout_user_prompt(run_id, (run.raw_ask or "").strip())
    role_map = payload.provider_roles or {}
    records = []
    prepared = []

    # Validate the whole selection before any model receives a message.
    for provider_id in payload.selected_providers:
        canonical_id = resolve_provider_id(provider_id)
        try:
            adapter = get_provider(canonical_id)
        except KeyError:
            raise HTTPException(
                status_code=400,
                detail=f"unknown_provider: {provider_id!r} is not registered. Use GET /providers.",
            )
        role: ProviderRole | None = (
            role_map.get(provider_id)
            or role_map.get(canonical_id)
            or _DEFAULT_ROLES.get(provider_id)
            or _DEFAULT_ROLES.get(canonical_id)
            or ("researcher" if canonical_id.startswith("local_") else None)
        )
        if role is None:
            raise HTTPException(
                status_code=400,
                detail=f"No default ProviderRole for {provider_id!r}; supply provider_roles in the request body.",
            )

        prepared.append((canonical_id, adapter, role))

    for canonical_id, adapter, _ in prepared:
        record_activity(run_id, "queued", canonical_id, getattr(adapter, "model", None),
                        detail="Ready to dispatch" if len(prepared) <= payload.concurrency else "Awaiting available request slot", phase="answer", round_index=0)

    semaphore = semaphore if semaphore is not None else asyncio.Semaphore(payload.concurrency)

    async def run_one(canonical_id, adapter, role):
        cap = adapter.capabilities
        model = getattr(adapter, "model", None)
        policy = evaluate_single_provider_policy(run, cap, sensitivity)
        reason = None
        if not cap.enabled:
            reason = _format_run_error("provider_disabled", cap.disabled_reason or "provider not enabled")
        elif cap.requires_external_network and policy.requires_confirmation and not payload.external_provider_confirmation:
            reason = _format_run_error("external_provider_blocked", f"confirmation required for sensitivity {sensitivity!r}")
        if reason:
            record_activity(run_id, "blocked", canonical_id, model, detail="Model unavailable or external confirmation required", phase="answer", round_index=0)
            pr = save_provider_run(run_id, canonical_id, role, model, "error", None, reason, None, None)
            if on_result is not None: on_result(pr)
            return pr
        status, result = await bounded_call(control, adapter, prompt, role, semaphore, payload.timeout_seconds)
        err_msg = None if status == "success" else (_normalize_adapter_error(result.error) if status == "error" else result.error)
        est = 0.0 if status == "success" and not cap.requires_external_network else None
        pr = save_provider_run(
            run_id, canonical_id, role, model, status, result.output if status == "success" else None,
            err_msg, result.latency_ms, est, result.input_tokens, result.output_tokens,
        )
        # Cancelled-before-dispatch was already recorded by bounded_call.
        if not (status == "cancelled" and result.latency_ms == 0):
            stage = {"success": "succeeded", "error": "failed", "timeout": "timeout", "cancelled": "cancelled"}[status]
            record_activity(run_id, stage, canonical_id, model, latency_ms=result.latency_ms,
                            detail="Final response saved" if status == "success" else activity_result_detail(status, result, local=not cap.requires_external_network),
                            phase="answer", round_index=0, input_tokens=result.input_tokens,
                            output_tokens=result.output_tokens, estimated_cost_usd=est)
        if on_result is not None: on_result(pr)
        return pr

    records = await asyncio.gather(*(run_one(*item) for item in prepared))
    record_activity(run_id, "fanout_complete", detail="All selected model calls resolved", phase="answer", round_index=0)
    return FanoutResponse(run_id=run_id, provider_runs=records)
