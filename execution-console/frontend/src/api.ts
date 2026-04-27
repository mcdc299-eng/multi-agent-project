import type {
  CompressionResponse,
  ImplementationTarget,
  ImplementationTaskResponse,
  ReframeResponse,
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
