from __future__ import annotations

from fastapi import HTTPException

from app.models import FanoutRequest, FanoutResponse, ProviderRole
from app.providers.registry import get_provider, resolve_provider_id
from app.services.provider_policy import effective_sensitivity, evaluate_single_provider_policy
from app.services.provider_run_store import save_provider_run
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


async def execute_fanout(run_id: str, payload: FanoutRequest) -> FanoutResponse:
    run = get_run(run_id)
    sensitivity = effective_sensitivity(run)
    # Chat-first: bounded prior turns + current raw message. Reframes stay off the provider wire.
    prompt = build_fanout_user_prompt(run_id, (run.raw_ask or "").strip())
    role_map = payload.provider_roles or {}
    records = []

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
        )
        if role is None:
            raise HTTPException(
                status_code=400,
                detail=f"No default ProviderRole for {provider_id!r}; supply provider_roles in the request body.",
            )

        cap = adapter.capabilities
        policy = evaluate_single_provider_policy(run, cap, sensitivity)

        if not cap.enabled:
            pr = save_provider_run(
                run_id=run_id,
                provider_id=canonical_id,
                provider_role=role,
                model=getattr(adapter, "model", None),
                status="error",
                output=None,
                error=_format_run_error("provider_disabled", cap.disabled_reason or "provider not enabled"),
                latency_ms=None,
                estimated_cost_usd=None,
            )
            records.append(pr)
            continue

        if cap.requires_external_network and policy.requires_confirmation and not payload.external_provider_confirmation:
            pr = save_provider_run(
                run_id=run_id,
                provider_id=canonical_id,
                provider_role=role,
                model=getattr(adapter, "model", None),
                status="error",
                output=None,
                error=_format_run_error(
                    "external_provider_blocked",
                    f"confirmation required for sensitivity {sensitivity!r}",
                ),
                latency_ms=None,
                estimated_cost_usd=None,
            )
            records.append(pr)
            continue

        try:
            result = await adapter.send_prompt(prompt, role)
        except Exception as exc:  # noqa: BLE001
            pr = save_provider_run(
                run_id=run_id,
                provider_id=canonical_id,
                provider_role=role,
                model=getattr(adapter, "model", None),
                status="error",
                output=None,
                error=_format_run_error("provider_error", str(exc)),
                latency_ms=None,
                estimated_cost_usd=None,
            )
            records.append(pr)
            continue

        status = "error" if result.error else "success"
        err_msg = _normalize_adapter_error(result.error) if result.error else None
        is_mock = cap.provider_type == "mock"
        est: float | None
        if status == "success":
            est = 0.0 if is_mock else None
        else:
            est = None

        pr = save_provider_run(
            run_id=run_id,
            provider_id=canonical_id,
            provider_role=role,
            model=getattr(adapter, "model", None),
            status=status,
            output=result.output if status == "success" else None,
            error=err_msg,
            latency_ms=result.latency_ms,
            estimated_cost_usd=est,
        )
        records.append(pr)

    return FanoutResponse(run_id=run_id, provider_runs=records)
