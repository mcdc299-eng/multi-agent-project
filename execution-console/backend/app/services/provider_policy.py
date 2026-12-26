from __future__ import annotations

from app.models import (
    ProviderCapability,
    ProviderPolicyDecision,
    ProviderPolicyResponse,
    RunRecord,
    Sensitivity,
    WarningLevel,
)

_SENSITIVITY_RANK: dict[Sensitivity, int] = {
    "shareable": 0,
    "project-related": 1,
    "work-related": 2,
    "private": 3,
    "sensitive": 4,
}


def effective_sensitivity(run: RunRecord) -> Sensitivity:
    """Return the strictest classification in this run's complete parent lineage."""
    from app.services.run_store import get_run

    sensitivity = run.sensitivity
    parent_id = run.parent_run_id
    visited = {run.id}
    while parent_id and parent_id not in visited:
        visited.add(parent_id)
        parent = get_run(parent_id)
        if _SENSITIVITY_RANK[parent.sensitivity] > _SENSITIVITY_RANK[sensitivity]:
            sensitivity = parent.sensitivity
        parent_id = parent.parent_run_id
    return sensitivity


def requires_external_confirmation(sensitivity: Sensitivity) -> bool:
    """True when external-network providers require explicit fanout confirmation."""
    return sensitivity in ("work-related", "private", "sensitive")


def evaluate_single_provider_policy(
    run: RunRecord,
    cap: ProviderCapability,
    sensitivity: Sensitivity | None = None,
) -> ProviderPolicyDecision:
    """
    Per-provider policy for external fanout. Does not call providers or read API keys.
    """
    if not cap.requires_external_network or cap.provider_type == "mock":
        return ProviderPolicyDecision(
            provider_id=cap.provider_id,
            allowed=True,
            requires_confirmation=False,
            reason="Mock/local provider: no external confirmation required.",
            warning_level="none",
        )

    sens: Sensitivity = sensitivity or effective_sensitivity(run)
    if sens in ("shareable", "project-related"):
        wl: WarningLevel = "info" if sens == "project-related" else "none"
        return ProviderPolicyDecision(
            provider_id=cap.provider_id,
            allowed=True,
            requires_confirmation=False,
            reason=f"Sensitivity {sens!r} allows external providers without extra confirmation.",
            warning_level=wl,
        )

    if sens == "work-related":
        return ProviderPolicyDecision(
            provider_id=cap.provider_id,
            allowed=False,
            requires_confirmation=True,
            reason="work-related runs require explicit confirmation before external AI providers are called.",
            warning_level="caution",
        )

    if sens == "private":
        return ProviderPolicyDecision(
            provider_id=cap.provider_id,
            allowed=False,
            requires_confirmation=True,
            reason="private runs require explicit confirmation before external AI providers are called.",
            warning_level="caution",
        )

    if sens == "sensitive":
        return ProviderPolicyDecision(
            provider_id=cap.provider_id,
            allowed=False,
            requires_confirmation=True,
            reason="sensitive runs require explicit confirmation before external AI providers are called.",
            warning_level="high",
        )

    return ProviderPolicyDecision(
        provider_id=cap.provider_id,
        allowed=False,
        requires_confirmation=True,
        reason=f"Unknown sensitivity {sens!r}; treat as requiring confirmation for external providers.",
        warning_level="high",
    )


def evaluate_provider_policy(run: RunRecord, selected_provider_ids: list[str]) -> ProviderPolicyResponse:
    from app.providers.registry import get_provider

    sensitivity = effective_sensitivity(run)
    decisions: list[ProviderPolicyDecision] = []
    for pid in selected_provider_ids:
        try:
            adapter = get_provider(pid)
        except KeyError:
            decisions.append(
                ProviderPolicyDecision(
                    provider_id=pid,
                    allowed=False,
                    requires_confirmation=False,
                    reason="Unknown provider id.",
                    warning_level="high",
                )
            )
            continue
        decisions.append(evaluate_single_provider_policy(run, adapter.capabilities, sensitivity))

    requires_any_confirmation = any(d.requires_confirmation for d in decisions)
    return ProviderPolicyResponse(
        run_id=run.id,
        sensitivity=sensitivity,
        decisions=decisions,
        requires_any_confirmation=requires_any_confirmation,
    )
