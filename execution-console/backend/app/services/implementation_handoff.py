from app.models import ImplementationTaskRequest, ImplementationTaskResponse


def build_implementation_task(
    payload: ImplementationTaskRequest,
) -> ImplementationTaskResponse:
    implementation_prompt = (
        "Objective:\n"
        "Deliver the requested change using a small, testable implementation.\n\n"
        "Context:\n"
        f"{payload.reframed_prompt}\n\n"
        "In Scope:\n"
        "- Implement only what is required for this task.\n"
        "- Keep changes minimal and maintainable.\n\n"
        "Out of Scope:\n"
        "- New UI/frontend unless explicitly requested.\n"
        "- External provider API integration.\n"
        "- Database/schema introduction unless explicitly requested.\n\n"
        "Files Likely to Change:\n"
        "- app/main.py\n"
        "- app/models.py\n"
        "- app/services/*.py\n"
        "- README.md\n\n"
        "Implementation Steps:\n"
        "1) Confirm requirements and boundaries.\n"
        "2) Implement minimal code changes.\n"
        "3) Validate behavior with local commands.\n"
        "4) Report what was changed and why.\n\n"
        "Acceptance Criteria:\n"
        "- Behavior matches requested outcome.\n"
        "- Inputs are validated.\n"
        "- Output format is clear and consistent.\n\n"
        "Verifier Commands:\n"
        "- uvicorn app.main:app --reload\n"
        "- curl http://127.0.0.1:8000/health\n\n"
        "Stop Conditions:\n"
        "- Stop if requirements conflict or are underspecified.\n"
        "- Stop if requested changes require prohibited integrations.\n"
        "- Stop after acceptance criteria are met and verified."
    )

    return ImplementationTaskResponse(
        target=payload.target,
        implementation_prompt=implementation_prompt,
    )
