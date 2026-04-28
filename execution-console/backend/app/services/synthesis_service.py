from __future__ import annotations

import hashlib
from collections.abc import Sequence

from fastapi import HTTPException

from app.models import CompressedOutputType, ProviderRunRecord, RunRecord, SynthesisRequest, SynthesisResponse
from app.providers.mock_providers import classify_mock_prompt
from app.services.provider_run_store import list_provider_runs
from app.services.run_store import create_artifact, get_run


def _hash_snippet(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]


def _pick_compressed_type(run: RunRecord) -> CompressedOutputType:
    if run.compressed_output_type:
        return run.compressed_output_type
    return "decision"


def _first_substantive_line(output: str | None) -> str:
    if not output:
        return "(no text)"
    for ln in output.splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("- **Role**") or s.startswith("- **Input fingerprint**") or s.startswith("- **Trace**"):
            continue
        cleaned = s.lstrip("- ").strip()
        if cleaned:
            return cleaned[:400]
    return "(no substantive line)"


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

    prompt = (run.reframed_prompt or run.raw_ask or "").strip()
    prompt_clip = prompt[:220] + ("…" if len(prompt) > 220 else "")
    kind = classify_mock_prompt(prompt)

    combined = "\n".join(r.output or "" for r in selected)
    fh = _hash_snippet(combined)

    bullets: list[str] = []
    for r in sorted(selected, key=lambda x: x.provider_id):
        line = _first_substantive_line(r.output)
        bullets.append(f"- **{r.provider_id}**: {line}")

    best_answer = "\n".join(
        [
            f"**Joint recommendation** (local deterministic merge; fingerprint `{fh}`)",
            "",
            f"Grounded in your ask: {prompt_clip!r}",
            "",
            "**Merged takeaways from agents:**",
            *bullets,
            "",
            "Weigh the critic’s gaps and risks against the generalist framing and the recommender’s proposed next step.",
        ]
    )

    why = (
        "This synthesis merges successful mock agent outputs without external APIs or web search. "
        f"It is deterministic for regression testing (hash `{fh}`)."
    )

    crit_outputs = [
        (r.output or "")
        for r in selected
        if "critic" in r.provider_id or r.provider_role == "critic"
    ]
    disagreements_parts: list[str] = []
    if len(selected) >= 2:
        disagreements_parts.append(
            "Agents emphasize different angles; reconcile their priorities with your constraints before acting."
        )
    if any("missing" in o.lower() or "risks" in o.lower() for o in crit_outputs):
        disagreements_parts.append(
            "The critic highlights open constraints; do not treat any shortlist as final until those are addressed."
        )
    if kind == "shopping":
        disagreements_parts.append(
            "Price and availability are not verified here; confirm live listings before purchasing."
        )
    important_disagreements = (
        "\n".join(f"- {p}" for p in disagreements_parts)
        if disagreements_parts
        else "- No strong contradictions surfaced in these deterministic mock replies."
    )

    if kind == "shopping":
        missing_assumptions = "\n".join(
            [
                "- Live pricing, tax, shipping, and regional SKUs are not modeled.",
                "- Hands-on factors (keyboard, thermals, noise) are not evaluated here.",
            ]
        )
    elif kind == "software_meta":
        missing_assumptions = "\n".join(
            [
                "- Target deployment environment and secrets handling are assumed unspecified.",
                "- Real provider latency, quotas, and network failures are not simulated.",
            ]
        )
    else:
        missing_assumptions = "\n".join(
            [
                "- Real-world constraints and stakeholder preferences may not be fully captured in the ask.",
                "- Mock outputs are illustrative, not a substitute for domain expertise or live data.",
            ]
        )

    n_ok = len(selected)
    conf_val = min(0.95, 0.55 + 0.08 * n_ok)
    confidence = f"{conf_val:.2f} (mock; based on count of successful provider runs: {n_ok})"

    evidence_quality = "mock_deterministic_local — no live model evidence"

    risk_lines = [ln for o in crit_outputs for ln in o.splitlines() if "risk" in ln.lower() and ln.strip()]
    if risk_lines:
        risk = risk_lines[0].strip()[:2000]
    elif crit_outputs:
        risk = "See critic output for caveats."
    else:
        risk = "No critic output in synthesis set; risk review may be incomplete."

    best_next_action = run.best_next_action or ""
    if not best_next_action:
        for r in selected:
            if "recommender" in r.provider_id and r.output:
                for line in r.output.splitlines():
                    stripped = line.strip()
                    if stripped.startswith("### Recommended next step") or stripped.startswith("### Next step"):
                        continue
                    if stripped.startswith(("1.", "2.", "3.", "- ")) and len(stripped) > 10:
                        best_next_action = stripped.lstrip("- ").strip()
                        break
                if best_next_action:
                    break
    if not best_next_action:
        for r in selected:
            if r.output:
                for line in r.output.splitlines():
                    stripped = line.strip()
                    if stripped.startswith("**Follow-up**:"):
                        best_next_action = stripped.replace("**Follow-up**:", "").strip()
                        break
                if best_next_action:
                    break
    if not best_next_action:
        best_next_action = "Review agent replies and export Markdown/JSON for this run when ready."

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
