import { useState } from "react";

import {
  compressPersistedRun,
  createRun,
  exportRunJson,
  exportRunMarkdown,
  generatePersistedImplementationTask,
  listArtifacts,
  listRuns,
  reframeRun,
} from "./api";
import { CompressionPanel } from "./components/CompressionPanel";
import { ImplementationHandoffPanel } from "./components/ImplementationHandoffPanel";
import { RawAskInput } from "./components/RawAskInput";
import { ReframedPromptPanel } from "./components/ReframedPromptPanel";
import { RunTypeSelector } from "./components/RunTypeSelector";
import { SensitivitySelector } from "./components/SensitivitySelector";
import type {
  ArtifactRecord,
  CompressionResponse,
  ImplementationTarget,
  ImplementationTaskResponse,
  ReframeResponse,
  RunRecord,
  RunType,
  Sensitivity,
} from "./types";

export default function App() {
  const [rawAsk, setRawAsk] = useState("");
  const [runType, setRunType] = useState<RunType>("implementation");
  const [sensitivity, setSensitivity] = useState<Sensitivity>("project-related");
  const [target, setTarget] = useState<ImplementationTarget>("cursor");
  const [currentRunId, setCurrentRunId] = useState<string | null>(null);
  const [runs, setRuns] = useState<RunRecord[]>([]);
  const [artifacts, setArtifacts] = useState<ArtifactRecord[]>([]);
  const [reframe, setReframe] = useState<ReframeResponse | null>(null);
  const [editablePrompt, setEditablePrompt] = useState("");
  const [implementationTask, setImplementationTask] = useState<ImplementationTaskResponse | null>(
    null,
  );
  const [compression, setCompression] = useState<CompressionResponse | null>(null);
  const [exportMarkdownText, setExportMarkdownText] = useState("");
  const [exportJsonText, setExportJsonText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const refreshRuns = async () => {
    const runList = await listRuns();
    setRuns(runList);
  };

  const onCreateRun = async () => {
    setLoading(true);
    setError(null);
    try {
      const run = await createRun({
        raw_ask: rawAsk,
        run_type: runType,
        sensitivity,
      });
      setCurrentRunId(run.id);
      setReframe(null);
      setEditablePrompt(run.reframed_prompt ?? "");
      setImplementationTask(null);
      setCompression(null);
      setArtifacts([]);
      setExportMarkdownText("");
      setExportJsonText("");
      await refreshRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  const onReframe = async () => {
    if (!currentRunId) {
      setError("Create a run first.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const result = await reframeRun(currentRunId);
      setReframe(result);
      setEditablePrompt(result.reframed_prompt);
      await refreshRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  const onGenerateImplementation = async () => {
    if (!currentRunId) {
      setError("Create a run first.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const result = await generatePersistedImplementationTask(currentRunId, target);
      setImplementationTask(result);
      const artifactList = await listArtifacts(currentRunId);
      setArtifacts(artifactList);
      await refreshRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  const onCompress = async () => {
    if (!currentRunId) {
      setError("Create a run first.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const result = await compressPersistedRun(currentRunId);
      setCompression(result);
      await refreshRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  const onExportMarkdown = async () => {
    if (!currentRunId) {
      setError("Create a run first.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const exportResult = await exportRunMarkdown(currentRunId);
      setExportMarkdownText(exportResult.content_markdown);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  const onExportJson = async () => {
    if (!currentRunId) {
      setError("Create a run first.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const exportResult = await exportRunJson(currentRunId);
      setExportJsonText(JSON.stringify(exportResult.content, null, 2));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main style={{ maxWidth: 980, margin: "0 auto", padding: 16, fontFamily: "Arial, sans-serif" }}>
      <h1>Multi-Agent Execution Console (Slice 3)</h1>
      <p>Local persistence, run history, and export are enabled with SQLite.</p>

      <section style={{ border: "1px solid #ccc", borderRadius: 8, padding: 12, marginBottom: 12 }}>
        <RawAskInput value={rawAsk} onChange={setRawAsk} />
        <div style={{ display: "flex", gap: 16, marginTop: 8 }}>
          <RunTypeSelector value={runType} onChange={setRunType} />
          <SensitivitySelector value={sensitivity} onChange={setSensitivity} />
        </div>
        <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
          <button type="button" onClick={onCreateRun} disabled={loading}>
            Create Run
          </button>
          <button type="button" onClick={onReframe} disabled={loading}>
            Reframe Run
          </button>
        </div>
        <p style={{ marginTop: 8 }}>
          <strong>Current Run ID:</strong> {currentRunId ?? "None"}
        </p>
      </section>

      <section style={{ border: "1px solid #ccc", borderRadius: 8, padding: 12, marginBottom: 12 }}>
        <h2>Run History</h2>
        <button type="button" onClick={refreshRuns} disabled={loading}>
          Refresh Runs
        </button>
        <ul>
          {runs.map((run) => (
            <li key={run.id}>
              <code>{run.id}</code> - {run.run_type} - {run.sensitivity}
            </li>
          ))}
        </ul>
      </section>

      <section style={{ border: "1px solid #ccc", borderRadius: 8, padding: 12, marginBottom: 12 }}>
        <h2>Reframed Prompt</h2>
        <ReframedPromptPanel
          reframe={reframe}
          editablePrompt={editablePrompt}
          onPromptChange={setEditablePrompt}
        />
      </section>

      <section style={{ border: "1px solid #ccc", borderRadius: 8, padding: 12, marginBottom: 12 }}>
        <h2>Implementation Handoff</h2>
        <ImplementationHandoffPanel target={target} onTargetChange={setTarget} task={implementationTask} />
        <button type="button" style={{ marginTop: 10 }} onClick={onGenerateImplementation} disabled={loading}>
          Generate Implementation Task
        </button>
      </section>

      <section style={{ border: "1px solid #ccc", borderRadius: 8, padding: 12, marginBottom: 12 }}>
        <h2>Compression</h2>
        <button type="button" onClick={onCompress} disabled={loading}>
          Compress Run to Action
        </button>
        <CompressionPanel result={compression} />
      </section>

      <section style={{ border: "1px solid #ccc", borderRadius: 8, padding: 12, marginBottom: 12 }}>
        <h2>Artifacts</h2>
        <ul>
          {artifacts.map((artifact) => (
            <li key={artifact.id}>
              <strong>{artifact.artifact_type}</strong>: {artifact.title}
            </li>
          ))}
        </ul>
      </section>

      <section style={{ border: "1px solid #ccc", borderRadius: 8, padding: 12, marginBottom: 12 }}>
        <h2>Export</h2>
        <div style={{ display: "flex", gap: 8 }}>
          <button type="button" onClick={onExportMarkdown} disabled={loading}>
            Export Markdown
          </button>
          <button type="button" onClick={onExportJson} disabled={loading}>
            Export JSON
          </button>
        </div>
        {exportMarkdownText ? <pre style={{ whiteSpace: "pre-wrap" }}>{exportMarkdownText}</pre> : null}
        {exportJsonText ? <pre style={{ whiteSpace: "pre-wrap" }}>{exportJsonText}</pre> : null}
      </section>

      {error ? <p style={{ color: "crimson" }}>Error: {error}</p> : null}
    </main>
  );
}
