from __future__ import annotations

import hashlib
from collections.abc import Sequence

from fastapi import HTTPException

from app.models import CompressedOutputType, ProviderRunRecord, RunRecord, SynthesisRequest, SynthesisResponse
from app.services.provider_run_store import list_provider_runs
from app.services.run_store import create_artifact, get_run


def _hash_snippet(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]


def _pick_compressed_type(run: RunRecord) -> CompressedOutputType:
    if run.compressed_output_type:
        return run.compressed_output_type
    return "decision"


def build_synthesis_markdown(
    response: SynthesisResponse,
    used_runs: Sequence[ProviderRunRecord],
) -> str:
    lines = [
        "# Synthesis summary (local deterministic)",
        "",
        "## Best answer",
        response.best_answer,
        "",
        "## Why",
        response.why,
        "",
        "## Important disagreements",
        response.important_disagreements,
        "",
        "## Missing assumptions",
        response.missing_assumptions,
        "",
        "## Confidence",
        response.confidence,
        "",
        "## Evidence quality",
        response.evidence_quality,
        "",
        "## Risk",
        response.risk,
        "",
        "## Best next action",
        response.best_next_action,
        "",
        "## Compressed output type",
        response.compressed_output_type,
        "",
        "## Provider runs used",
    ]
    for pr in used_runs:
        lines.append(f"- `{pr.id}` **{pr.provider_id}** ({pr.status})")
    return "\n".join(lines)


def execute_synthesis(run_id: str, payload: SynthesisRequest) -> SynthesisResponse:
    run = get_run(run_id)
    all_runs = list_provider_runs(run_id)
    if payload.provider_run_ids:
        wanted = set(payload.provider_run_ids)
        selected = [r for r in all_runs if r.id in wanted]
        if len(selected) != len(wanted):
            raise HTTPException(status_code=404, detail="One or more provider_run_ids were not found for this run")
    else:
        selected = [r for r in all_runs if r.status in ("success", "ok") and r.output]

    if not selected:
        raise HTTPException(
            status_code=400,
            detail="No successful provider runs available for synthesis; run fanout first or adjust provider_run_ids.",
        )

    by_id = {r.provider_id: r for r in selected}
    arch = by_id.get("mock_architect")
    crit = by_id.get("mock_critic")
    impl = by_id.get("mock_implementer")

    combined = "\n".join(r.output or "" for r in selected)
    fh = _hash_snippet(combined)

    best_answer = "\n".join(
        [
            f"- **Consolidated view** (mock fingerprint `{fh}`):",
            f"- From architecture: prioritize boundaries and persistence described in the architect output.",
            f"- From implementation: follow numbered steps in the implementer output when present.",
            "- From critique: treat residual risk as requiring human confirmation before execution.",
        ]
    )

    why = (
        "Local deterministic synthesis merged successful mock provider outputs without external APIs. "
        f"Inputs hashed to `{fh}` for stable regression testing."
    )

    disagreements_parts: list[str] = []
    if crit and crit.output and "Residual risk" in crit.output:
        disagreements_parts.append("Critic flags residual risk while architect/implementer assume mock-safe execution.")
    if arch and impl:
        disagreements_parts.append("Architect emphasizes structure; implementer emphasizes concrete steps—prioritize steps for near-term work.")
    important_disagreements = (
        "\n".join(f"- {p}" for p in disagreements_parts)
        if disagreements_parts
        else "- No strong contradictions detected in mock outputs (expected for deterministic templates)."
    )

    missing_assumptions = "\n".join(
        [
            "- Real deployment environment and operator constraints are not modeled in mock mode.",
            "- Tooling and repository layout are assumed generic unless stated in the original ask.",
            "- Cost and latency are not representative of production providers.",
        ]
    )

    n_ok = len(selected)
    conf_val = min(0.95, 0.55 + 0.08 * n_ok)
    confidence = f"{conf_val:.2f} (mock; based on count of successful provider runs: {n_ok})"

    evidence_quality = "mock_deterministic_local — no live model evidence"

    if crit and crit.output:
        risk = next((ln for ln in crit.output.splitlines() if ln.strip()), "See critic output.")
    else:
        risk = "Critic not included in synthesis set; risk review may be incomplete."

    best_next_action = run.best_next_action or ""
    if not best_next_action and impl and impl.output:
        for line in impl.output.splitlines():
            stripped = line.strip()
            if stripped.startswith("1."):
                best_next_action = stripped
                break
    if not best_next_action:
        best_next_action = "Review synthesis and export Markdown/JSON for this run."

    out_type = _pick_compressed_type(run)

    response = SynthesisResponse(
        run_id=run_id,
        best_answer=best_answer,
        why=why,
        important_disagreements=important_disagreements,
        missing_assumptions=missing_assumptions,
        confidence=confidence,
        evidence_quality=evidence_quality,
        risk=risk[:2000],
        best_next_action=str(best_next_action)[:2000],
        compressed_output_type=out_type,
    )

    artifact_body = build_synthesis_markdown(response, selected)
    create_artifact(
        run_id=run_id,
        artifact_type="synthesis_summary",
        title="Synthesis summary (local)",
        content_markdown=artifact_body,
    )

    return response
