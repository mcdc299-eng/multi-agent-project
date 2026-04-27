import { useState } from "react";

import { compressRun, generateImplementationTask, reframePrompt } from "./api";
import { CompressionPanel } from "./components/CompressionPanel";
import { ImplementationHandoffPanel } from "./components/ImplementationHandoffPanel";
import { RawAskInput } from "./components/RawAskInput";
import { ReframedPromptPanel } from "./components/ReframedPromptPanel";
import { RunTypeSelector } from "./components/RunTypeSelector";
import { SensitivitySelector } from "./components/SensitivitySelector";
import type {
  CompressionResponse,
  ImplementationTarget,
  ImplementationTaskResponse,
  ReframeResponse,
  RunType,
  Sensitivity,
} from "./types";

export default function App() {
  const [rawAsk, setRawAsk] = useState("");
  const [runType, setRunType] = useState<RunType>("implementation");
  const [sensitivity, setSensitivity] = useState<Sensitivity>("project-related");
  const [target, setTarget] = useState<ImplementationTarget>("cursor");
  const [reframe, setReframe] = useState<ReframeResponse | null>(null);
  const [editablePrompt, setEditablePrompt] = useState("");
  const [implementationTask, setImplementationTask] = useState<ImplementationTaskResponse | null>(
    null,
  );
  const [compression, setCompression] = useState<CompressionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const onReframe = async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await reframePrompt({
        raw_ask: rawAsk,
        run_type: runType,
        sensitivity,
      });
      setReframe(result);
      setEditablePrompt(result.reframed_prompt);
      setImplementationTask(null);
      setCompression(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  const onGenerateImplementation = async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await generateImplementationTask({
        reframed_prompt: editablePrompt,
        target,
      });
      setImplementationTask(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  const onCompress = async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await compressRun({
        run_type: runType,
        input_text: editablePrompt || rawAsk,
      });
      setCompression(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main style={{ maxWidth: 980, margin: "0 auto", padding: 16, fontFamily: "Arial, sans-serif" }}>
      <h1>Multi-Agent Execution Console (Slice 2)</h1>
      <p>Local-only scaffold for prompt reframing, implementation handoff, and run compression.</p>

      <section style={{ border: "1px solid #ccc", borderRadius: 8, padding: 12, marginBottom: 12 }}>
        <RawAskInput value={rawAsk} onChange={setRawAsk} />
        <div style={{ display: "flex", gap: 16, marginTop: 8 }}>
          <RunTypeSelector value={runType} onChange={setRunType} />
          <SensitivitySelector value={sensitivity} onChange={setSensitivity} />
        </div>
        <button type="button" style={{ marginTop: 10 }} onClick={onReframe} disabled={loading}>
          Reframe
        </button>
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
          Compress to Action
        </button>
        <CompressionPanel result={compression} />
      </section>

      {error ? <p style={{ color: "crimson" }}>Error: {error}</p> : null}
    </main>
  );
}
