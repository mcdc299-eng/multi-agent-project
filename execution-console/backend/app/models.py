from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


RunType = Literal["decision", "implementation", "architecture", "critique", "research"]
Sensitivity = Literal["shareable", "project-related", "work-related", "private", "sensitive"]
ImplementationTarget = Literal["cursor", "copilot", "claude_code", "codex_cli"]
CompressedOutputType = Literal[
    "decision",
    "implementation_task",
    "experiment",
    "artifact",
    "behavior_change",
    "defer_with_reason",
]
ArtifactType = Literal[
    "decision_record",
    "implementation_prompt",
    "architecture_spec",
    "critique_report",
    "research_brief",
    "markdown_export",
    "json_export",
    "provider_comparison",
    "synthesis_summary",
]

ProviderType = Literal[
    "chat_reasoning",
    "research",
    "implementation_target",
    "local_private",
    "mock",
]
CostCategory = Literal["free_local", "low", "medium", "high", "unknown"]

ProviderRole = Literal[
    "architect",
    "critic",
    "synthesizer",
    "researcher",
    "implementer",
    "alternative_perspective",
]

WarningLevel = Literal["none", "info", "caution", "high"]


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str


class AuthLoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=5000)


class AuthStatusResponse(BaseModel):
    auth_enabled: bool
    authenticated: bool
    username: str | None = None
    mode: Literal["disabled", "enabled"] = "disabled"
    misconfigured: bool = False
    config_error: str | None = None


class OpsPreflightResponse(BaseModel):
    ready_for_vps_trial: bool
    checks: dict[str, bool]
    warnings: list[str]
    recommendations: list[str]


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


class CompressRunRequest(BaseModel):
    run_type: RunType
    input_text: str = Field(min_length=3, max_length=10000)


class CompressRunResponse(BaseModel):
    compressed_output_type: CompressedOutputType
    summary: str
    best_next_action: str
    success_signal: str
    stop_condition: str


class Artifact(BaseModel):
    artifact_type: ArtifactType
    title: str = Field(min_length=3, max_length=200)
    content_markdown: str = Field(min_length=1, max_length=50000)


CompletionStatus = Literal["open", "completed", "deferred"]


class CreateDecisionRecordRequest(BaseModel):
    compressed_output_type: CompressedOutputType
    decision: str | None = Field(default=None, max_length=10000)
    chosen_option: str | None = Field(default=None, max_length=5000)
    reason: str = Field(min_length=1, max_length=20000)
    alternatives_rejected: str | None = Field(default=None, max_length=20000)
    risks: str | None = Field(default=None, max_length=20000)
    confidence: str = Field(min_length=1, max_length=2000)
    next_action: str = Field(min_length=1, max_length=10000)
    success_signal: str | None = Field(default=None, max_length=5000)
    stop_condition: str | None = Field(default=None, max_length=5000)


class DecisionRecord(BaseModel):
    id: str
    run_id: str
    compressed_output_type: CompressedOutputType
    decision: str | None = None
    chosen_option: str | None = None
    reason: str
    alternatives_rejected: str | None = None
    risks: str | None = None
    confidence: str
    next_action: str
    success_signal: str | None = None
    stop_condition: str | None = None
    created_at: datetime


class CompleteRunRequest(BaseModel):
    decision_record: CreateDecisionRecordRequest


class CreateRunRequest(BaseModel):
    raw_ask: str = Field(min_length=5, max_length=5000)
    run_type: RunType
    sensitivity: Sensitivity


class CreateFollowUpRunRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)
    run_type: RunType | None = None
    sensitivity: Sensitivity | None = None


class RunRecord(BaseModel):
    id: str
    raw_ask: str
    run_type: RunType
    sensitivity: Sensitivity
    parent_run_id: str | None = None
    conversation_id: str | None = None
    reframed_prompt: str | None = None
    compressed_output_type: CompressedOutputType | None = None
    compression_summary: str | None = None
    best_next_action: str | None = None
    success_signal: str | None = None
    stop_condition: str | None = None
    completion_status: CompletionStatus = "open"
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class SaveImplementationTaskRequest(BaseModel):
    target: ImplementationTarget


class ArtifactRecord(BaseModel):
    id: str
    run_id: str
    artifact_type: ArtifactType
    title: str
    content_markdown: str
    created_at: datetime


class CreateArtifactRequest(BaseModel):
    artifact_type: ArtifactType
    title: str = Field(min_length=3, max_length=200)
    content_markdown: str = Field(min_length=1, max_length=50000)


class ExportMarkdownResponse(BaseModel):
    run_id: str
    content_markdown: str


class ExportJsonResponse(BaseModel):
    run_id: str
    content: dict[str, Any]


class ProviderCapability(BaseModel):
    provider_id: str
    display_name: str
    provider_type: ProviderType
    supports_streaming: bool
    supports_files: bool
    supports_web: bool
    supports_code_execution: bool
    requires_external_network: bool
    cost_category: CostCategory
    configured: bool = True
    enabled: bool = True
    disabled_reason: str | None = None


class ProviderCallResult(BaseModel):
    """Result of a single mock/local provider invocation (no external I/O)."""

    output: str | None = None
    error: str | None = None
    latency_ms: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None


class ProviderRunRecord(BaseModel):
    id: str
    run_id: str
    provider_id: str
    provider_role: ProviderRole
    model: str | None = None
    status: str
    output: str | None = None
    error: str | None = None
    latency_ms: int | None = None
    estimated_cost_usd: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    created_at: datetime


class ConversationTurnBundle(BaseModel):
    run: RunRecord
    provider_runs: list[ProviderRunRecord]


class ConversationThreadResponse(BaseModel):
    turns: list[ConversationTurnBundle]


class CompleteRunResponse(BaseModel):
    run: RunRecord
    decision_record: DecisionRecord
    created_artifact_id: str


class RunReviewResponse(BaseModel):
    run: RunRecord
    provider_runs: list[ProviderRunRecord]
    artifacts: list[ArtifactRecord]
    decision_records: list[DecisionRecord]
    recommended_completion_type: CompressedOutputType
    missing_items: list[str]
    can_complete: bool


class ProviderPolicyDecision(BaseModel):
    provider_id: str
    allowed: bool
    requires_confirmation: bool
    reason: str
    warning_level: WarningLevel


class ProviderPolicyRequest(BaseModel):
    selected_providers: list[str] = Field(min_length=1)


class ProviderPolicyResponse(BaseModel):
    run_id: str
    sensitivity: Sensitivity
    decisions: list[ProviderPolicyDecision]
    requires_any_confirmation: bool


class FanoutRequest(BaseModel):
    selected_providers: list[str] = Field(min_length=1, max_length=16)
    provider_roles: dict[str, ProviderRole] | None = None
    external_provider_confirmation: bool = False
    confirmation_note: str | None = Field(default=None, max_length=2000)
    concurrency: int = Field(default=8, ge=1, le=8)
    timeout_seconds: float = Field(default=180, ge=0.05, le=300)


class FanoutResponse(BaseModel):
    run_id: str
    provider_runs: list[ProviderRunRecord]


class SynthesisRequest(BaseModel):
    provider_run_ids: list[str] | None = None


class SynthesisResponse(BaseModel):
    run_id: str
    best_answer: str
    why: str
    important_disagreements: str
    missing_assumptions: str
    confidence: str
    evidence_quality: str
    risk: str
    best_next_action: str
    compressed_output_type: CompressedOutputType


class ProviderReadinessEntry(BaseModel):
    provider_id: str
    display_name: str
    configured: bool
    enabled: bool
    requires_external_network: bool
    disabled_reason: str | None = None


class ProvidersReadinessResponse(BaseModel):
    real_providers_enabled: bool
    providers: list[ProviderReadinessEntry]
    can_run_real_smoke: bool
    notes: list[str]


class ProviderSmokeTestRequest(BaseModel):
    selected_providers: list[str] = Field(min_length=1)
    message: str | None = Field(default=None, max_length=4000)
    external_provider_confirmation: bool = False


class ProviderSmokeTestResult(BaseModel):
    provider_id: str
    display_name: str
    status: Literal["success", "error"]
    output: str | None = None
    error: str | None = None
    latency_ms: int | None = None


class ProviderSmokeTestResponse(BaseModel):
    results: list[ProviderSmokeTestResult]
