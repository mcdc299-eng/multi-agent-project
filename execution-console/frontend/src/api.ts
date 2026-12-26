import type {
  AuthStatusResponse,
  ArtifactRecord,
  CompleteRunResponse,
  CompressionResponse,
  CompressedOutputType,
  ConversationThreadResponse,
  ExportJsonResponse,
  ExportMarkdownResponse,
  FanoutResponse,
  ImplementationTarget,
  ImplementationTaskResponse,
  ProviderCapability,
  ProviderPolicyResponse,
  ProvidersReadinessResponse,
  ProviderSmokeTestResponse,
  ProviderRole,
  ProviderRunRecord,
  ReframeResponse,
  RunRecord,
  RunReviewResponse,
  RunType,
  Sensitivity,
  SynthesisResponse,
} from "./types";

const DEFAULT_API_BASE = "http://127.0.0.1:8000";

/** API origin for requests; matches VITE_EXECUTION_CONSOLE_API_BASE_URL at build/dev time. */
export function getApiBaseUrl(): string {
  const v = import.meta.env.VITE_EXECUTION_CONSOLE_API_BASE_URL;
  if (typeof v === "string" && v.trim()) {
    return v.trim().replace(/\/$/, "");
  }
  return DEFAULT_API_BASE;
}

const BASE_URL = getApiBaseUrl();

async function postJson<T>(path: string, body: object): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw new Error(`Request failed (${response.status}): ${await response.text()}`);
  }
  return (await response.json()) as T;
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, { credentials: "include" });
  if (!response.ok) {
    throw new Error(`Request failed (${response.status}): ${await response.text()}`);
  }
  return (await response.json()) as T;
}

export function reframePrompt(input: {
  raw_ask: string;
  run_type: RunType;
  sensitivity: Sensitivity;
}): Promise<ReframeResponse> {
  return postJson<ReframeResponse>("/prompts/reframe", input);
}

export function generateImplementationTask(input: {
  reframed_prompt: string;
  target: ImplementationTarget;
}): Promise<ImplementationTaskResponse> {
  return postJson<ImplementationTaskResponse>("/implementation-task", input);
}

export function compressRun(input: {
  run_type: RunType;
  input_text: string;
}): Promise<CompressionResponse> {
  return postJson<CompressionResponse>("/runs/compress", input);
}

export function createRun(input: {
  raw_ask: string;
  run_type: RunType;
  sensitivity: Sensitivity;
}): Promise<RunRecord> {
  return postJson<RunRecord>("/runs", input);
}

export function followUpRun(
  parentRunId: string,
  input: { message: string; run_type?: RunType; sensitivity?: Sensitivity },
): Promise<RunRecord> {
  const body: Record<string, unknown> = { message: input.message };
  if (input.run_type !== undefined) {
    body.run_type = input.run_type;
  }
  if (input.sensitivity !== undefined) {
    body.sensitivity = input.sensitivity;
  }
  return postJson<RunRecord>(`/runs/${parentRunId}/follow-up`, body);
}

export function getConversationThread(runId: string): Promise<ConversationThreadResponse> {
  return getJson<ConversationThreadResponse>(`/runs/${runId}/conversation-thread`);
}

export function listRuns(): Promise<RunRecord[]> {
  return getJson<RunRecord[]>("/runs");
}

export function reframeRun(runId: string): Promise<ReframeResponse> {
  return postJson<ReframeResponse>(`/runs/${runId}/reframe`, {});
}

export function compressPersistedRun(runId: string): Promise<CompressionResponse> {
  return postJson<CompressionResponse>(`/runs/${runId}/compress`, {});
}

export function generatePersistedImplementationTask(
  runId: string,
  target: ImplementationTarget,
): Promise<ImplementationTaskResponse> {
  return postJson<ImplementationTaskResponse>(`/runs/${runId}/implementation-task`, { target });
}

export function listArtifacts(runId: string): Promise<ArtifactRecord[]> {
  return getJson<ArtifactRecord[]>(`/runs/${runId}/artifacts`);
}

export function exportRunMarkdown(runId: string): Promise<ExportMarkdownResponse> {
  return getJson<ExportMarkdownResponse>(`/runs/${runId}/export/markdown`);
}

export function exportRunJson(runId: string): Promise<ExportJsonResponse> {
  return getJson<ExportJsonResponse>(`/runs/${runId}/export/json`);
}

export function listProviders(): Promise<ProviderCapability[]> {
  return getJson<ProviderCapability[]>("/providers");
}

export function fetchProviderReadiness(): Promise<ProvidersReadinessResponse> {
  return getJson<ProvidersReadinessResponse>("/providers/readiness");
}

export function postProviderSmokeTest(input: {
  selected_providers: string[];
  message?: string | null;
  external_provider_confirmation: boolean;
}): Promise<ProviderSmokeTestResponse> {
  return postJson<ProviderSmokeTestResponse>("/providers/smoke-test", {
    selected_providers: input.selected_providers,
    message: input.message ?? undefined,
    external_provider_confirmation: input.external_provider_confirmation,
  });
}

export function fetchProviderPolicy(
  runId: string,
  selectedProviders: string[],
): Promise<ProviderPolicyResponse> {
  return postJson<ProviderPolicyResponse>(`/runs/${runId}/provider-policy`, {
    selected_providers: selectedProviders,
  });
}

export function fanoutRun(
  runId: string,
  selectedProviders: string[],
  providerRoles: Record<string, ProviderRole>,
  options?: {
    external_provider_confirmation?: boolean;
    confirmation_note?: string | null;
  },
): Promise<FanoutResponse> {
  return postJson<FanoutResponse>(`/runs/${runId}/fanout`, {
    selected_providers: selectedProviders,
    provider_roles: providerRoles,
    external_provider_confirmation: options?.external_provider_confirmation ?? false,
    confirmation_note: options?.confirmation_note ?? undefined,
  });
}

export function listProviderRuns(runId: string): Promise<ProviderRunRecord[]> {
  return getJson<ProviderRunRecord[]>(`/runs/${runId}/provider-runs`);
}

export function synthesizeRun(runId: string, providerRunIds?: string[]): Promise<SynthesisResponse> {
  const body = providerRunIds?.length ? { provider_run_ids: providerRunIds } : {};
  return postJson<SynthesisResponse>(`/runs/${runId}/synthesize`, body);
}

export function getRunReview(runId: string): Promise<RunReviewResponse> {
  return getJson<RunReviewResponse>(`/runs/${runId}/review`);
}

export function completeRun(
  runId: string,
  decisionRecord: {
    compressed_output_type: CompressedOutputType;
    decision?: string | null;
    chosen_option?: string | null;
    reason: string;
    alternatives_rejected?: string | null;
    risks?: string | null;
    confidence: string;
    next_action: string;
    success_signal?: string | null;
    stop_condition?: string | null;
  },
): Promise<CompleteRunResponse> {
  return postJson<CompleteRunResponse>(`/runs/${runId}/complete`, {
    decision_record: decisionRecord,
  });
}

export function getAuthStatus(): Promise<AuthStatusResponse> {
  return getJson<AuthStatusResponse>("/auth/status");
}

export function login(input: {
  username: string;
  password: string;
}): Promise<AuthStatusResponse> {
  return postJson<AuthStatusResponse>("/auth/login", input);
}

export function logout(): Promise<{ status: string }> {
  return postJson<{ status: string }>("/auth/logout", {});
}

export function getLocalModels(): Promise<import("./types").LocalModelsState> {
  return getJson("/local-models");
}

export async function saveLocalSettings(input: {
  backend: import("./types").LocalBackend;
  base_url: string;
}): Promise<import("./types").LocalModelsState> {
  const response = await fetch(`${BASE_URL}/local-models/settings`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(input),
  });
  if (!response.ok) throw new Error(`Settings request failed (${response.status}): ${await response.text()}`);
  return response.json();
}
export function discoverLocalModels(): Promise<import("./types").LocalModelsState> {
  return postJson("/local-models/discover", {});
}
export function testLocalModel(provider_id: string): Promise<import("./types").LocalModelTestResult> {
  return postJson("/local-models/test", { provider_id });
}
export function getRunActivity(runId: string): Promise<{events: import("./types").AgentActivityEvent[]}> {
  return getJson(`/runs/${encodeURIComponent(runId)}/activity`);
}

export function orchestrateRun(runId: string, input: import("./types").OrchestrationRequest): Promise<import("./types").DeliberationState> {
  return postJson(`/runs/${encodeURIComponent(runId)}/orchestrate`, input);
}
export function getDeliberation(runId: string): Promise<import("./types").DeliberationState> {
  return getJson(`/runs/${encodeURIComponent(runId)}/deliberation`);
}
export function cancelRoom(runId: string): Promise<{ cancelled: boolean }> {
  return postJson(`/runs/${encodeURIComponent(runId)}/cancel`, {});
}
export function getOpsMonitor(): Promise<import("./types").OpsMonitor> {
  return getJson("/ops/monitor");
}

export async function deleteConversation(conversationId: string): Promise<{ deleted: boolean }> {
  const response = await fetch(`${BASE_URL}/conversations/${encodeURIComponent(conversationId)}`, {method: "DELETE", credentials: "include"});
  if (!response.ok) throw new Error(`Delete failed (${response.status}): ${await response.text()}`);
  return response.json();
}

export async function exportConversationMarkdown(conversationId: string): Promise<string> {
  const response = await fetch(`${BASE_URL}/conversations/${encodeURIComponent(conversationId)}/export/markdown`, {credentials: "include"});
  if (!response.ok) throw new Error(`Export failed (${response.status}): ${await response.text()}`);
  return response.text();
}
