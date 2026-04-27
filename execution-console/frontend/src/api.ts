import type {
  ArtifactRecord,
  CompressionResponse,
  ExportJsonResponse,
  ExportMarkdownResponse,
  ImplementationTarget,
  ImplementationTaskResponse,
  ReframeResponse,
  RunRecord,
  RunType,
  Sensitivity,
} from "./types";

const BASE_URL = "http://127.0.0.1:8000";

async function postJson<T>(path: string, body: object): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw new Error(`Request failed (${response.status}): ${await response.text()}`);
  }
  return (await response.json()) as T;
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`);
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
