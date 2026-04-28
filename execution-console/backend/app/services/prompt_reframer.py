from app.models import ReframeRequest, ReframeResponse
from app.services.provider_policy import requires_external_confirmation


def reframe_prompt(payload: ReframeRequest) -> ReframeResponse:
    desired_outcome = f"Produce a {payload.run_type} outcome that is directly actionable."
    current_context = (
        "User provided an initial rough ask that needs structure before execution."
    )

    constraints = [
        "Keep recommendations scoped to this repository only.",
        "No external AI provider calls in this slice.",
        f"Sensitivity classification: {payload.sensitivity}.",
    ]

    if requires_external_confirmation(payload.sensitivity):
        constraints.append(
            "External AI provider fanout requires explicit confirmation on the server and in the UI for this sensitivity."
        )

    evaluation_criteria = [
        "Output is specific and executable.",
        "Scope boundaries are explicit.",
        "Validation path is clear.",
    ]

    required_output_format = (
        "Return concise sections for objective, constraints, steps, checks, and done criteria."
    )
    next_action = "Generate an implementation task prompt for the selected coding target."

    reframed_prompt = (
        f"Run Type: {payload.run_type}\n"
        f"Sensitivity: {payload.sensitivity}\n"
        f"Raw Ask: {payload.raw_ask}\n\n"
        "Reframe this ask into an execution-ready plan with clear scope, constraints, "
        "acceptance criteria, verification commands, and stop conditions."
    )

    return ReframeResponse(
        desired_outcome=desired_outcome,
        current_context=current_context,
        constraints=constraints,
        evaluation_criteria=evaluation_criteria,
        required_output_format=required_output_format,
        next_action=next_action,
        reframed_prompt=reframed_prompt,
    )
