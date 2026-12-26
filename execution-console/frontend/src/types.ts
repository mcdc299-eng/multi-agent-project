export type RunType =
  | "decision"
  | "implementation"
  | "architecture"
  | "critique"
  | "research";

export type Sensitivity =
  | "shareable"
  | "project-related"
  | "work-related"
  | "private"
  | "sensitive";

export type ImplementationTarget =
  | "cursor"
  | "copilot"
  | "claude_code"
  | "codex_cli";

export type CompressedOutputType =
  | "decision"
  | "implementation_task"
  | "experiment"
  | "artifact"
  | "behavior_change"
  | "defer_with_reason";

export type ArtifactType =
  | "decision_record"
  | "implementation_prompt"
  | "architecture_spec"
  | "critique_report"
  | "research_brief"
  | "markdown_export"
  | "json_export"
  | "provider_comparison"
  | "synthesis_summary";

export interface ReframeResponse {
  desired_outcome: string;
  current_context: string;
  constraints: string[];
  evaluation_criteria: string[];
  required_output_format: string;
  next_action: string;
  reframed_prompt: string;
}

export interface ImplementationTaskResponse {
  target: ImplementationTarget;
  implementation_prompt: string;
}

export interface CompressionResponse {
  compressed_output_type: CompressedOutputType;
  summary: string;
  best_next_action: string;
  success_signal: string;
  stop_condition: string;
}

export type CompletionStatus = "open" | "completed" | "deferred";

export interface RunRecord {
  id: string;
  raw_ask: string;
  run_type: RunType;
  sensitivity: Sensitivity;
  parent_run_id?: string | null;
  conversation_id?: string | null;
  reframed_prompt: string | null;
  compressed_output_type: CompressedOutputType | null;
  compression_summary: string | null;
  best_next_action: string | null;
  success_signal: string | null;
  stop_condition: string | null;
  completion_status: CompletionStatus;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DecisionRecord {
  id: string;
  run_id: string;
  compressed_output_type: CompressedOutputType;
  decision: string | null;
  chosen_option: string | null;
  reason: string;
  alternatives_rejected: string | null;
  risks: string | null;
  confidence: string;
  next_action: string;
  success_signal: string | null;
  stop_condition: string | null;
  created_at: string;
}

export interface ArtifactRecord {
  id: string;
  run_id: string;
  artifact_type: ArtifactType;
  title: string;
  content_markdown: string;
  created_at: string;
}

export interface ExportMarkdownResponse {
  run_id: string;
  content_markdown: string;
}

export interface ExportJsonResponse {
  run_id: string;
  content: Record<string, unknown>;
}

export type ProviderType =
  | "chat_reasoning"
  | "research"
  | "implementation_target"
  | "local_private"
  | "mock";

export type CostCategory = "free_local" | "low" | "medium" | "high" | "unknown";

export type ProviderRole =
  | "architect"
  | "critic"
  | "synthesizer"
  | "researcher"
  | "implementer"
  | "alternative_perspective";

export type WarningLevel = "none" | "info" | "caution" | "high";

export type ChatMode = "independent" | "discussion" | "consensus";
export type DeliberationAction = "start" | "discuss" | "synthesize";
export interface OrchestrationRequest {
  action: DeliberationAction;
  mode: ChatMode;
  selected_providers: string[];
  provider_roles: Record<string, ProviderRole>;
  synthesizer_provider_id: string | null;
  concurrency: number;
  timeout_seconds: number;

  external_provider_confirmation: boolean;
}
export interface DeliberationMessage {
  id: number;
  run_id: string;
  phase: "peer_review" | "synthesis";
  round_index: number;
  provider_id: string;
  model: string | null;
  status: "success" | "error" | "cancelled" | "timeout" | "blocked";
  output: string | null;
  error: string | null;
  latency_ms: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  estimated_cost_usd: number | null;
  created_at: string;
}
export interface DeliberationState {
  round_count: number;
  discussion_batch_start: number | null;
  discussion_batch_limit: number;
  discussion_batch_success_count: number;
  discussion_batch_attempt_count: number;
  active: boolean;
  cancelled: boolean;
  messages: DeliberationMessage[];
}
export interface OpsMonitor {
  storage_ok: boolean;
  local_runtime: { connected: boolean; backend: string; base_url: string; error: string | null };
  providers: Array<{ provider_id: string; calls: number; failed: number; mean_latency_ms: number | null; input_tokens: number | null; output_tokens: number | null; estimated_cost_usd: number | null }>;
  active_runs: number;
}
export interface ProviderPolicyDecision {
  provider_id: string;
  allowed: boolean;
  requires_confirmation: boolean;
  reason: string;
  warning_level: WarningLevel;
}

export interface ProviderPolicyResponse {
  run_id: string;
  sensitivity: Sensitivity;
  decisions: ProviderPolicyDecision[];
  requires_any_confirmation: boolean;
}

export interface ProviderCapability {
  provider_id: string;
  display_name: string;
  provider_type: ProviderType;
  supports_streaming: boolean;
  supports_files: boolean;
  supports_web: boolean;
  supports_code_execution: boolean;
  requires_external_network: boolean;
  cost_category: CostCategory;
  configured: boolean;
  enabled: boolean;
  disabled_reason?: string | null;
}

export interface ProviderReadinessEntry {
  provider_id: string;
  display_name: string;
  configured: boolean;
  enabled: boolean;
  requires_external_network: boolean;
  disabled_reason?: string | null;
}

export interface ProvidersReadinessResponse {
  real_providers_enabled: boolean;
  providers: ProviderReadinessEntry[];
  can_run_real_smoke: boolean;
  notes: string[];
}

export interface ProviderSmokeTestResult {
  provider_id: string;
  display_name: string;
  status: "success" | "error";
  output: string | null;
  error: string | null;
  latency_ms: number | null;
}

export interface ProviderSmokeTestResponse {
  results: ProviderSmokeTestResult[];
}

export interface ProviderRunRecord {
  id: string;
  run_id: string;
  provider_id: string;
  provider_role: ProviderRole;
  model: string | null;
  status: string;
  output: string | null;
  error: string | null;
  latency_ms: number | null;
  estimated_cost_usd: number | null;
  input_tokens?: number | null;
  output_tokens?: number | null;
  created_at: string;
}

export interface ConversationTurnBundle {
  run: RunRecord;
  provider_runs: ProviderRunRecord[];
}

export interface ConversationThreadResponse {
  turns: ConversationTurnBundle[];
}

export interface RunReviewResponse {
  run: RunRecord;
  provider_runs: ProviderRunRecord[];
  artifacts: ArtifactRecord[];
  decision_records: DecisionRecord[];
  recommended_completion_type: CompressedOutputType;
  missing_items: string[];
  can_complete: boolean;
}

export interface CompleteRunResponse {
  run: RunRecord;
  decision_record: DecisionRecord;
  created_artifact_id: string;
}

export interface FanoutResponse {
  run_id: string;
  provider_runs: ProviderRunRecord[];
}

export interface SynthesisResponse {
  run_id: string;
  best_answer: string;
  why: string;
  important_disagreements: string;
  missing_assumptions: string;
  confidence: string;
  evidence_quality: string;
  risk: string;
  best_next_action: string;
  compressed_output_type: string;
}

export interface AuthStatusResponse {
  auth_enabled: boolean;
  authenticated: boolean;
  username?: string | null;
  mode: "disabled" | "enabled";
  misconfigured: boolean;
  config_error?: string | null;
}

export type LocalBackend = "ollama" | "openai-compatible";
export interface LocalModelEntry {
  provider_id: string;
  model: string;
  display_name: string;
}
export interface LocalModelsState {
  backend: LocalBackend;
  base_url: string;
  connected: boolean;
  models: LocalModelEntry[];
  error: string | null;
}
export interface LocalModelTestResult {
  provider_id: string;
  status: "success" | "error";
  output: string | null;
  error: string | null;
  latency_ms: number | null;
}
export interface AgentActivityEvent {
  id: number;
  run_id: string;
  provider_id: string | null;
  model: string | null;
  stage: "queued" | "running" | "succeeded" | "failed" | "blocked" | "fanout_complete" | "cancelled" | "timeout" | "discussion_started" | "discussion_complete";
  phase?: string | null;
  round_index?: number | null;
  input_tokens?: number | null;
  output_tokens?: number | null;
  estimated_cost_usd?: number | null;
  created_at: string;
  latency_ms: number | null;
  detail: string | null;
}
