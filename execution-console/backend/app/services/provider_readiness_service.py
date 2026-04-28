from __future__ import annotations

from fastapi import HTTPException

from app.config import get_settings
from app.models import (
    ProviderReadinessEntry,
    ProvidersReadinessResponse,
    ProviderRole,
    ProviderSmokeTestRequest,
    ProviderSmokeTestResponse,
    ProviderSmokeTestResult,
)
from app.providers.registry import get_provider

REAL_EXTERNAL_PROVIDER_IDS: tuple[str, ...] = ("openai_responses", "anthropic_messages")

DEFAULT_SMOKE_MESSAGE = (
    "Reply with one short sentence confirming you are available in the multi-agent room."
)

_SMOKE_ROLE: ProviderRole = "researcher"


def build_providers_readiness() -> ProvidersReadinessResponse:
    settings = get_settings()
    real_providers_enabled = settings.enable_real_providers
    providers: list[ProviderReadinessEntry] = []
    notes: list[str] = []

    for pid in REAL_EXTERNAL_PROVIDER_IDS:
        adapter = get_provider(pid)
        cap = adapter.capabilities
        providers.append(
            ProviderReadinessEntry(
                provider_id=cap.provider_id,
                display_name=cap.display_name,
                configured=cap.configured,
                enabled=cap.enabled,
                requires_external_network=cap.requires_external_network,
                disabled_reason=cap.disabled_reason,
            )
        )

    if not real_providers_enabled:
        notes.append(
            "Real providers are off: set ENABLE_REAL_PROVIDERS=true in the backend .env, then restart the server."
        )
    if not settings.openai_api_key:
        notes.append("OpenAI is not configured: add an OpenAI API key in the backend environment (server only).")
    if not settings.anthropic_api_key:
        notes.append(
            "Anthropic is not configured: add an Anthropic API key in the backend environment (server only)."
        )

    can_run_real_smoke = real_providers_enabled and any(p.enabled for p in providers)

    return ProvidersReadinessResponse(
        real_providers_enabled=real_providers_enabled,
        providers=providers,
        can_run_real_smoke=can_run_real_smoke,
        notes=notes,
    )


async def execute_provider_smoke_test(payload: ProviderSmokeTestRequest) -> ProviderSmokeTestResponse:
    if not payload.external_provider_confirmation:
        raise HTTPException(
            status_code=400,
            detail=(
                "external_provider_confirmation_required: "
                "set external_provider_confirmation=true to run a live smoke test."
            ),
        )

    allowed = frozenset(REAL_EXTERNAL_PROVIDER_IDS)
    for pid in payload.selected_providers:
        if pid not in allowed:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"smoke_test_real_only: {pid!r} is not a supported real provider for smoke tests; "
                    "use only openai_responses and anthropic_messages."
                ),
            )

    message = (payload.message or "").strip() or DEFAULT_SMOKE_MESSAGE

    seen: set[str] = set()
    ordered_ids: list[str] = []
    for pid in payload.selected_providers:
        if pid not in seen:
            seen.add(pid)
            ordered_ids.append(pid)

    results: list[ProviderSmokeTestResult] = []
    for provider_id in ordered_ids:
        adapter = get_provider(provider_id)
        cap = adapter.capabilities
        if not cap.enabled:
            results.append(
                ProviderSmokeTestResult(
                    provider_id=cap.provider_id,
                    display_name=cap.display_name,
                    status="error",
                    output=None,
                    error=cap.disabled_reason or "provider_disabled: provider is not enabled.",
                    latency_ms=None,
                )
            )
            continue

        result = await adapter.send_prompt(message, _SMOKE_ROLE)
        if result.error:
            results.append(
                ProviderSmokeTestResult(
                    provider_id=cap.provider_id,
                    display_name=cap.display_name,
                    status="error",
                    output=None,
                    error=result.error,
                    latency_ms=result.latency_ms,
                )
            )
        else:
            results.append(
                ProviderSmokeTestResult(
                    provider_id=cap.provider_id,
                    display_name=cap.display_name,
                    status="success",
                    output=result.output,
                    error=None,
                    latency_ms=result.latency_ms,
                )
            )

    return ProviderSmokeTestResponse(results=results)
