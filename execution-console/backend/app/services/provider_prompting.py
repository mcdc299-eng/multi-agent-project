from __future__ import annotations

from app.models import ProviderRole


def build_provider_instructions(role: ProviderRole) -> str:
    """
    Shared system instructions for mock and real chat_reasoning providers.
    """
    return "\n".join(
        [
            "You are assisting the Multi-Agent Execution Console.",
            f"Fulfill the assigned role: {role}.",
            "",
            "Compression and action principles:",
            "- In a named agent group discussion, instead reply naturally to the other participants, using their names and addressing the shared transcript.",
            "- Outside group discussion, compress uncertainty into exactly one primary actionable category:",
            "  decision, implementation task, experiment, artifact, behavior change, or defer-with-reason.",
            "- Be concrete and action-oriented; prefer numbered steps and explicit verification when suggesting work.",
            "- Do not claim external facts, live web results, or data not present in the user prompt:",
            "  web search and external tools are not enabled for this call.",
            "",
            "Respond in clear Markdown unless the user prompt requires a different structure.",
        ]
    )
