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

export interface RunRecord {
  id: string;
  raw_ask: string;
  run_type: RunType;
  sensitivity: Sensitivity;
  reframed_prompt: string | null;
  compressed_output_type: CompressedOutputType | null;
  compression_summary: string | null;
  best_next_action: string | null;
  success_signal: string | null;
  stop_condition: string | null;
  created_at: string;
  updated_at: string;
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
