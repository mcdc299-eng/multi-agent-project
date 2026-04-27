from typing import Literal

from pydantic import BaseModel, Field


RunType = Literal["decision", "implementation", "architecture", "critique", "research"]
Sensitivity = Literal["shareable", "project-related", "work-related", "private", "sensitive"]
ImplementationTarget = Literal["cursor", "copilot", "claude_code", "codex_cli"]


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str


class ReframeRequest(BaseModel):
    raw_ask: str = Field(min_length=5, max_length=5000)
    run_type: RunType
    sensitivity: Sensitivity


class ReframeResponse(BaseModel):
    desired_outcome: str
    current_context: str
    constraints: list[str]
    evaluation_criteria: list[str]
    required_output_format: str
    next_action: str
    reframed_prompt: str


class ImplementationTaskRequest(BaseModel):
    reframed_prompt: str = Field(min_length=10, max_length=10000)
    target: ImplementationTarget


class ImplementationTaskResponse(BaseModel):
    target: ImplementationTarget
    implementation_prompt: str


