from app.models import CompressRunRequest, CompressRunResponse, CompressedOutputType


def _is_unclear_input(input_text: str) -> bool:
    stripped = input_text.strip()
    if len(stripped) < 20:
        return True
    words = [w for w in stripped.split(" ") if w]
    return len(words) < 4


def _default_output_type(run_type: str) -> CompressedOutputType:
    if run_type == "implementation":
        return "implementation_task"
    if run_type in {"architecture", "critique", "research"}:
        return "artifact"
    if run_type == "decision":
        return "decision"
    return "defer_with_reason"


def compress_run(payload: CompressRunRequest) -> CompressRunResponse:
    if _is_unclear_input(payload.input_text):
        return CompressRunResponse(
            compressed_output_type="defer_with_reason",
            summary="Input is too short or unclear to produce a reliable compressed outcome.",
            best_next_action="Clarify objective, scope, and constraints in 2-3 concrete sentences.",
            success_signal="A revised input includes a clear objective and at least one measurable outcome.",
            stop_condition="Stop and defer until clarification is provided.",
        )

    output_type = _default_output_type(payload.run_type)
    return CompressRunResponse(
        compressed_output_type=output_type,
        summary=(
            f"Compressed {payload.run_type} run into a deterministic {output_type} output "
            "focused on immediate execution."
        ),
        best_next_action="Proceed with the highest-confidence next step and verify against explicit criteria.",
        success_signal="The next action completes with expected behavior and no unresolved blockers.",
        stop_condition="Stop when acceptance criteria are met or a hard blocker requires reframing.",
    )
