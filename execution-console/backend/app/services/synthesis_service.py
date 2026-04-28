from __future__ import annotations

from collections.abc import Sequence

from fastapi import HTTPException

from app.models import CompressedOutputType, ProviderRunRecord, RunRecord, SynthesisRequest, SynthesisResponse
from app.providers.mock_providers import (
    classify_mock_prompt,
    extract_conversation_context,
    extract_current_user_message,
    extract_user_question,
)
from app.services.conversation_context import build_fanout_user_prompt
from app.services.provider_run_store import list_provider_runs
from app.services.run_store import create_artifact, get_run


def _pick_compressed_type(run: RunRecord) -> CompressedOutputType:
    if run.compressed_output_type:
        return run.compressed_output_type
    return "decision"


def _agent_label(provider_id: str) -> str:
    return {
        "mock_generalist": "Generalist",
        "mock_critic": "Critic",
        "mock_recommender": "Recommender",
        "mock_architect": "Development architect",
        "mock_dev_critic": "Development critic",
        "mock_implementer": "Development implementer",
    }.get(provider_id, "Agent")


def _first_substantive_line(output: str | None) -> str:
    if not output:
        return "(no text)"
    for ln in output.splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        low = s.lower()
        if low.startswith("- **role**") or low.startswith("- **input fingerprint**") or low.startswith("- **trace**"):
            continue
        if "fingerprint" in low or "`" in s and len(s) < 40:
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
        "# Joint recommendation (record)",
        "",
        "## Recommendation",
        response.best_answer,
        "",
        "## Key reasons",
        response.why,
        "",
        "## Caveats / disagreements",
        response.important_disagreements,
        "",
        "## Missing context",
        response.missing_assumptions,
        "",
        "## Confidence",
        response.confidence,
        "",
        "## Evidence",
        response.evidence_quality,
        "",
        "## Risk notes",
        response.risk,
        "",
        "## Next step",
        response.best_next_action,
        "",
        "## Compressed output type",
        response.compressed_output_type,
        "",
        "## Provider runs (technical)",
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

    synth_prompt = build_fanout_user_prompt(run_id, (run.raw_ask or "").strip())
    user_q = extract_user_question(extract_current_user_message(synth_prompt))
    prompt_clip = user_q[:200] + ("…" if len(user_q) > 200 else "")
    kind = classify_mock_prompt(synth_prompt)
    ctx_low = extract_conversation_context(synth_prompt).lower()
    combined_low = f"{ctx_low} {user_q.lower()}".strip()

    reason_bullets: list[str] = []
    for r in sorted(selected, key=lambda x: x.provider_id):
        line = _first_substantive_line(r.output)
        label = _agent_label(r.provider_id)
        reason_bullets.append(f"- **{label}**: {line}")

    if kind == "shopping_laptops":
        coding_travel = ("code" in combined_low or "coding" in combined_low) and (
            "travel" in combined_low or "portable" in combined_low
        )
        if coding_travel:
            lead = (
                "Since you mostly **code** and **travel**, favor a **lightweight productivity laptop** "
                "(about **14-inch class**) with strong **battery life**, a comfortable **keyboard**, and **16GB RAM** "
                "minimum—**32GB** if you use VMs or very heavy tooling. Skip bulky **gaming** laptops unless you truly need a discrete **GPU**."
            )
        else:
            lead = (
                f"For laptop shopping around your question (“{prompt_clip}”), prioritize **OS fit**, **RAM**, **battery**, "
                "**keyboard quality**, and **weight**—then shortlist a few **current** SKUs and verify **listings and prices** at retailers (nothing here is live web data)."
            )
        best_answer = "\n".join(
            [
                "### Recommendation",
                lead,
                "",
                "### Key reasons (from the agents)",
                *reason_bullets,
            ]
        )
    elif kind == "shopping":
        best_answer = "\n".join(
            [
                "### Recommendation",
                f"For “{prompt_clip}”, the best fit depends on **use case**, **OS preference**, **portability**, and how much **GPU performance** you want for light gaming. "
                "Around **$2,000**, pick **two non‑negotiable priorities** first—then compare a short list of models using **current prices** and hands‑on reviews.",
                "",
                "### Key reasons",
                *reason_bullets,
            ]
        )
    else:
        best_answer = "\n".join(
            [
                "### Recommendation",
                f"Given your question (“{prompt_clip}”), weigh the angles below together: the generalist frames options, the critic stress‑tests gaps, and the recommender points to a practical path forward.",
                "",
                "### Key reasons",
                *reason_bullets,
            ]
        )

    if kind == "shopping_laptops":
        why = (
            "The agents stayed on **laptop** trade‑offs—portability, **battery**, **RAM**, OS, and when a **gaming** GPU is worth the weight—using your thread, without browsing the web."
        )
    else:
        why = (
            "The generalist summarized trade‑offs, the critic listed missing constraints and risks, "
            "and the recommender outlined how to narrow the decision—based only on your message, without browsing the web."
        )

    crit_outputs = [
        (r.output or "")
        for r in selected
        if "critic" in r.provider_id or r.provider_role == "critic"
    ]
    disagreements_parts: list[str] = []
    if len(selected) >= 2:
        disagreements_parts.append(
            "The agents emphasize different angles; reconcile their priorities with your real constraints before you act."
        )
    if any("missing" in o.lower() or "risks" in o.lower() for o in crit_outputs):
        disagreements_parts.append(
            "The critic flags open questions—don’t treat any shortlist as final until those are answered."
        )
    if kind in ("shopping", "shopping_laptops"):
        disagreements_parts.append(
            "**Pricing and stock** change often; confirm at retailers before you buy—nothing here is a live quote."
        )
    important_disagreements = (
        "\n".join(f"- {p}" for p in disagreements_parts)
        if disagreements_parts
        else "- No major contradictions stood out across these replies."
    )

    if kind == "shopping_laptops":
        missing_assumptions = "\n".join(
            [
                "- Whether you need **macOS**, **Windows**, or **Linux** for your daily workflow.",
                "- **Screen size** and **weight** limits for how you actually travel.",
                "- If **discrete GPU** work (gaming, 3D, some ML) matters vs integrated graphics.",
                "- **Regional** availability, keyboard layout, and warranty where you live.",
            ]
        )
    elif kind == "shopping":
        missing_assumptions = "\n".join(
            [
                "- Exact **budget** after tax, accessories, and warranty extensions.",
                "- **Regional** availability and keyboard layout.",
                "- **Hands‑on** preferences (keyboard feel, fan noise, screen glare) you only notice in person.",
            ]
        )
    elif kind == "software_meta":
        missing_assumptions = "\n".join(
            [
                "- **Target environment** (who runs it, where it deploys).",
                "- **Secrets and compliance** constraints not stated in the chat.",
            ]
        )
    else:
        missing_assumptions = "\n".join(
            [
                "- **Stakeholders** and success criteria that weren’t spelled out.",
                "- **Timeline and budget** that could change the recommended path.",
            ]
        )

    n_ok = len(selected)
    conf_val = min(0.95, 0.55 + 0.08 * n_ok)
    confidence = (
        f"{conf_val:.2f} — estimated from {n_ok} successful agent "
        f"{'reply' if n_ok == 1 else 'replies'} in this chat."
    )

    evidence_quality = (
        "Merged from agent replies only; not a substitute for live product research, current store prices, or domain expertise."
    )

    risk_body = ""
    for o in crit_outputs:
        for ln in o.splitlines():
            s = ln.strip()
            if not s or s.startswith("#"):
                continue
            if "risk" in s.lower() and not s.lower().startswith("###"):
                risk_body = s.lstrip("- ").strip()
                break
        if risk_body:
            break
    if not risk_body and crit_outputs:
        risk_body = "See the critic’s section above for caveats."
    elif not risk_body:
        risk_body = "No critic reply was included in this merge."

    best_next_action = (run.best_next_action or "").strip()
    if not best_next_action:
        for r in selected:
            if "recommender" in r.provider_id and r.output:
                for line in r.output.splitlines():
                    stripped = line.strip()
                    if stripped.startswith("**Follow-up**:"):
                        best_next_action = stripped.replace("**Follow-up**:", "").strip()
                        break
                if best_next_action:
                    break
    if not best_next_action:
        for r in selected:
            if "recommender" in r.provider_id and r.output:
                for line in r.output.splitlines():
                    stripped = line.strip()
                    if stripped.startswith(("1.", "2.", "3.")) and len(stripped) > 15:
                        best_next_action = stripped
                        break
                if best_next_action:
                    break
    if not best_next_action:
        if kind == "shopping_laptops":
            best_next_action = (
                "Confirm **macOS vs Windows vs Linux**, pick your top two priorities (**battery**, **weight**, **RAM**, **GPU**), "
                "then shortlist three **current** laptop SKUs and compare **retailer** pricing and reviews."
            )
        elif kind == "shopping":
            best_next_action = (
                "Decide OS and your top two priorities (battery, GPU, weight, screen), then shortlist three laptops "
                "and compare **current** prices, warranty, and reviews."
            )
        else:
            best_next_action = "Review the agent replies above, then take one small concrete step to validate your riskiest assumption."

    out_type = _pick_compressed_type(run)

    response = SynthesisResponse(
        run_id=run_id,
        best_answer=best_answer,
        why=why,
        important_disagreements=important_disagreements,
        missing_assumptions=missing_assumptions,
        confidence=confidence,
        evidence_quality=evidence_quality,
        risk=risk_body[:2000],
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
