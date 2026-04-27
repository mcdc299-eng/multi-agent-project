from __future__ import annotations

from fastapi import HTTPException

from app.models import FanoutRequest, FanoutResponse, ProviderRole
from app.providers.registry import get_provider
from app.services.provider_run_store import save_provider_run
from app.services.run_store import get_run

_DEFAULT_ROLES: dict[str, ProviderRole] = {
    "mock_architect": "architect",
    "mock_critic": "critic",
    "mock_implementer": "implementer",
    "mock_faulty": "critic",
    "openai_responses": "architect",
    "anthropic_messages": "implementer",
}


async def execute_fanout(run_id: str, payload: FanoutRequest) -> FanoutResponse:
    run = get_run(run_id)
    prompt = run.reframed_prompt or run.raw_ask
    role_map = payload.provider_roles or {}
    records = []

    for provider_id in payload.selected_providers:
        try:
            adapter = get_provider(provider_id)
        except KeyError:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown provider_id: {provider_id!r}. Use GET /providers for available ids.",
            )
        role: ProviderRole | None = role_map.get(provider_id) or _DEFAULT_ROLES.get(provider_id)
        if role is None:
            raise HTTPException(
                status_code=400,
                detail=f"No default ProviderRole for {provider_id!r}; supply provider_roles in the request body.",
            )
        try:
            result = await adapter.send_prompt(prompt, role)
        except Exception as exc:  # noqa: BLE001 — capture without aborting fanout
            pr = save_provider_run(
                run_id=run_id,
                provider_id=provider_id,
                provider_role=role,
                model=getattr(adapter, "model", None),
                status="error",
                output=None,
                error=f"provider_exception: {exc}",
                latency_ms=None,
                estimated_cost_usd=None,
            )
            records.append(pr)
            continue

        status = "error" if result.error else "success"
        cap = adapter.capabilities
        is_mock = cap.provider_type == "mock"
        est: float | None
        if status == "success":
            est = 0.0 if is_mock else None
        else:
            est = None

        pr = save_provider_run(
            run_id=run_id,
            provider_id=provider_id,
            provider_role=role,
            model=getattr(adapter, "model", None),
            status=status,
            output=result.output if status == "success" else None,
            error=result.error,
            latency_ms=result.latency_ms,
            estimated_cost_usd=est,
        )
        records.append(pr)

    return FanoutResponse(run_id=run_id, provider_runs=records)
