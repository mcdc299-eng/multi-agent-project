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
