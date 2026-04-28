import { useEffect, useState } from "react";

import {
  compressPersistedRun,
  createRun,
  exportRunJson,
  exportRunMarkdown,
  fetchProviderPolicy,
  fanoutRun,
  getApiBaseUrl,
  getAuthStatus,
  generatePersistedImplementationTask,
  login,
  listArtifacts,
  listProviderRuns,
  listProviders,
  listRuns,
  logout,
  reframeRun,
  synthesizeRun,
} from "./api";
import { CompressionPanel } from "./components/CompressionPanel";
import { ImplementationHandoffPanel } from "./components/ImplementationHandoffPanel";
import { RawAskInput } from "./components/RawAskInput";
import { ReframedPromptPanel } from "./components/ReframedPromptPanel";
import { RunReviewPanel } from "./components/RunReviewPanel";
import { RunTypeSelector } from "./components/RunTypeSelector";
import { SensitivitySelector } from "./components/SensitivitySelector";
import type {
  AuthStatusResponse,
  ArtifactRecord,
  CompressionResponse,
  ImplementationTarget,
  ImplementationTaskResponse,
  ProviderCapability,
  ProviderPolicyResponse,
  ProviderRole,
  ProviderRunRecord,
  ReframeResponse,
  RunRecord,
  RunType,
  Sensitivity,
  SynthesisResponse,
} from "./types";

const DEFAULT_FANOUT_ROLES: Record<string, ProviderRole> = {
  mock_architect: "architect",
  mock_critic: "critic",
  mock_implementer: "implementer",
  mock_faulty: "critic",
  openai_responses: "architect",
  anthropic_messages: "implementer",
};

async function copyText(label: string, text: string, onError: (m: string) => void) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    onError(`Could not copy ${label}`);
  }
}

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
  const [providers, setProviders] = useState<ProviderCapability[]>([]);
  const [selectedProviderIds, setSelectedProviderIds] = useState<string[]>([
    "mock_architect",
    "mock_critic",
    "mock_implementer",
  ]);
  const [providerRuns, setProviderRuns] = useState<ProviderRunRecord[]>([]);
  const [synthesis, setSynthesis] = useState<SynthesisResponse | null>(null);
  const [providerPolicy, setProviderPolicy] = useState<ProviderPolicyResponse | null>(null);
  const [externalProviderConfirm, setExternalProviderConfirm] = useState(false);
  const [authStatus, setAuthStatus] = useState<AuthStatusResponse | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [loginUsername, setLoginUsername] = useState("");
  const [loginPassword, setLoginPassword] = useState("");

  useEffect(() => {
    void (async () => {
      try {
        const status = await getAuthStatus();
        setAuthStatus(status);
        if (status.username) {
          setLoginUsername(status.username);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load auth status");
      } finally {
        setAuthLoading(false);
      }
    })();
  }, []);

  useEffect(() => {
    if (!authStatus) {
      return;
    }
    if (authStatus.auth_enabled && !authStatus.authenticated) {
      setProviders([]);
      return;
    }
    void (async () => {
      try {
        const list = await listProviders();
        setProviders(list);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load providers");
      }
    })();
  }, [authStatus]);

  useEffect(() => {
    setExternalProviderConfirm(false);
  }, [selectedProviderIds]);

  useEffect(() => {
    if (!currentRunId || selectedProviderIds.length === 0) {
      setProviderPolicy(null);
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const pol = await fetchProviderPolicy(currentRunId, selectedProviderIds);
        if (!cancelled) {
          setProviderPolicy(pol);
        }
      } catch {
        if (!cancelled) {
          setProviderPolicy(null);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [currentRunId, selectedProviderIds]);

  const refreshRuns = async () => {
    const runList = await listRuns();
    setRuns(runList);
  };

  const toggleProvider = (id: string) => {
    const cap = providers.find((p) => p.provider_id === id);
    if (cap && !cap.enabled) {
      return;
    }
    setSelectedProviderIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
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
      setProviderRuns([]);
      setSynthesis(null);
      setExportMarkdownText("");
      setExportJsonText("");
      setProviderPolicy(null);
      setExternalProviderConfirm(false);
      setSelectedProviderIds((sel) => {
        if (providers.length === 0) {
          return sel;
        }
        return sel.filter((pid) => providers.find((p) => p.provider_id === pid)?.enabled === true);
      });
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

  const onFanout = async () => {
    if (!currentRunId) {
      setError("Create a run first.");
      return;
    }
    if (selectedProviderIds.length === 0) {
      setError("Select at least one mock provider.");
      return;
    }
    const needsExternalConfirm =
      Boolean(providerPolicy?.requires_any_confirmation) &&
      selectedProviderIds.some(
        (id) => providers.find((p) => p.provider_id === id)?.requires_external_network,
      );
    if (needsExternalConfirm && !externalProviderConfirm) {
      setError(
        "This run requires explicit confirmation before sending content to external AI providers. Check the box below.",
      );
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const roles = Object.fromEntries(
        selectedProviderIds.map((id) => {
          const role = DEFAULT_FANOUT_ROLES[id] ?? "researcher";
          return [id, role];
        }),
      ) as Record<string, ProviderRole>;
      await fanoutRun(currentRunId, selectedProviderIds, roles, {
        external_provider_confirmation: externalProviderConfirm,
      });
      const pr = await listProviderRuns(currentRunId);
      setProviderRuns(pr);
      const artifactList = await listArtifacts(currentRunId);
      setArtifacts(artifactList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  const onSynthesize = async () => {
    if (!currentRunId) {
      setError("Create a run first.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const okRuns = providerRuns
        .filter((r) => (r.status === "success" || r.status === "ok") && r.output)
        .map((r) => r.id);
      const result = await synthesizeRun(
        currentRunId,
        okRuns.length > 0 ? okRuns : undefined,
      );
      setSynthesis(result);
      const artifactList = await listArtifacts(currentRunId);
      setArtifacts(artifactList);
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

  const onLogin = async () => {
    setLoading(true);
    setError(null);
    try {
      const status = await login({ username: loginUsername, password: loginPassword });
      setAuthStatus(status);
      setLoginPassword("");
      await refreshRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  };

  const onLogout = async () => {
    setLoading(true);
    setError(null);
    try {
      await logout();
      const status = await getAuthStatus();
      setAuthStatus(status);
      setCurrentRunId(null);
      setRuns([]);
      setArtifacts([]);
      setProviderRuns([]);
      setSynthesis(null);
      setReframe(null);
      setImplementationTask(null);
      setCompression(null);
      setExportMarkdownText("");
      setExportJsonText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Logout failed");
    } finally {
      setLoading(false);
    }
  };

  if (authLoading) {
    return (
      <main className="ec-app">
        <section className="ec-card">
          <h2>Authentication</h2>
          <p>Loading authentication status...</p>
        </section>
      </main>
    );
  }

  if (authStatus?.auth_enabled && !authStatus.authenticated) {
    return (
      <main className="ec-app">
        <h1>Multi-Agent Execution Console (Slice 10)</h1>
        <section className="ec-card">
          <h2>Sign in</h2>
          {authStatus.misconfigured ? (
            <p className="ec-error-banner">
              Auth is enabled but misconfigured: {authStatus.config_error || "missing required values"}.
            </p>
          ) : (
            <>
              <p>Single-user authentication is enabled for this instance.</p>
              <label style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 10 }}>
                Username
                <input
                  className="ec-textarea"
                  style={{ minHeight: 44 }}
                  value={loginUsername}
                  onChange={(e) => setLoginUsername(e.target.value)}
                  disabled={loading}
                />
              </label>
              <label style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 10 }}>
                Password
                <input
                  type="password"
                  className="ec-textarea"
                  style={{ minHeight: 44 }}
                  value={loginPassword}
                  onChange={(e) => setLoginPassword(e.target.value)}
                  disabled={loading}
                />
              </label>
              <div className="ec-actions">
                <button type="button" className="ec-btn ec-btn-primary" onClick={onLogin} disabled={loading}>
                  Login
                </button>
              </div>
            </>
          )}
          {error ? <p className="ec-error-banner">Error: {error}</p> : null}
        </section>
      </main>
    );
  }

  return (
    <main className="ec-app">
      <h1>Multi-Agent Execution Console (Slice 10)</h1>
      <p className="ec-intro">
        Mock fanout works offline. OpenAI and Anthropic are opt-in via server <code>.env</code> only; API keys
        never leave the backend. Work-related, private, and sensitive runs require an explicit confirmation
        checkbox before external providers receive the prompt. For phone access, use a trusted LAN or Tailscale
        only; see docs.
      </p>

      <div className="ec-access-panel" aria-label="Connection status">
        <strong>Access status</strong>
        <dl>
          <dt>API base URL</dt>
          <dd>
            <code>{getApiBaseUrl()}</code>
          </dd>
          <dt>Current run</dt>
          <dd>
            {currentRunId ? (
              <code>{currentRunId}</code>
            ) : (
              <span style={{ color: "#64748b" }}>None selected</span>
            )}
          </dd>
          <dt>Auth</dt>
          <dd>
            {authStatus?.auth_enabled ? (
              <>
                enabled{authStatus.username ? ` (${authStatus.username})` : ""}
                {" "}
                <button type="button" className="ec-btn" onClick={onLogout} disabled={loading}>
                  Logout
                </button>
              </>
            ) : (
              "disabled (local development mode)"
            )}
          </dd>
        </dl>
        <p className="ec-access-warn">
          Private / LAN use only. Do not expose publicly without auth. Do not port-forward on your router to this
          app.
        </p>
      </div>

      <section className="ec-card">
        <RawAskInput value={rawAsk} onChange={setRawAsk} />
        <div className="ec-row">
          <RunTypeSelector value={runType} onChange={setRunType} />
          <SensitivitySelector value={sensitivity} onChange={setSensitivity} />
        </div>
        <div className="ec-actions">
          <button type="button" className="ec-btn ec-btn-primary" onClick={onCreateRun} disabled={loading}>
            Create Run
          </button>
          <button type="button" className="ec-btn" onClick={onReframe} disabled={loading}>
            Reframe Run
          </button>
        </div>
      </section>

      <section className="ec-card">
        <h2>Run History</h2>
        <button type="button" className="ec-btn" onClick={refreshRuns} disabled={loading}>
          Refresh Runs
        </button>
        <ul className="ec-run-list">
          {runs.map((run) => (
            <li key={run.id}>
              <code>{run.id}</code> - {run.run_type} - {run.sensitivity}
            </li>
          ))}
        </ul>
      </section>

      <section className="ec-card">
        <h2>Reframed Prompt</h2>
        <ReframedPromptPanel
          reframe={reframe}
          editablePrompt={editablePrompt}
          onPromptChange={setEditablePrompt}
        />
      </section>

      <section className="ec-card">
        <h2>Providers</h2>
        <p style={{ fontSize: 14 }}>
          Select providers, then run fanout (uses reframed prompt when available). Disabled providers are shown
          but cannot be selected until enabled on the server.
        </p>
        {providerPolicy && providerPolicy.requires_any_confirmation ? (
          <div className="ec-external-warn">
            <strong>External provider warning</strong>
            <p style={{ margin: "8px 0 0", fontSize: 14 }}>
              This run’s sensitivity (<code>{providerPolicy.sensitivity}</code>) requires explicit confirmation
              before content is sent to external-network providers. Review each decision below.
            </p>
            <ul style={{ fontSize: 13, margin: "8px 0 0", paddingLeft: 20 }}>
              {providerPolicy.decisions
                .filter((d) => d.requires_confirmation)
                .map((d) => (
                  <li key={d.provider_id}>
                    <code>{d.provider_id}</code> — {d.reason} (warning: {d.warning_level})
                  </li>
                ))}
            </ul>
            <label style={{ display: "flex", alignItems: "flex-start", gap: 8, marginTop: 10, fontSize: 14 }}>
              <input
                type="checkbox"
                checked={externalProviderConfirm}
                onChange={(e) => setExternalProviderConfirm(e.target.checked)}
                disabled={loading}
              />
              <span>I understand this will send this run content to selected external AI providers.</span>
            </label>
          </div>
        ) : null}
        <div className="ec-provider-list">
          {providers.map((p) => (
            <div
              key={p.provider_id}
              className={`ec-provider-card ${p.enabled ? "ec-provider-card-enabled" : "ec-provider-card-disabled"}`}
            >
              <label style={{ display: "flex", alignItems: "flex-start", gap: 8 }}>
                <input
                  type="checkbox"
                  disabled={!p.enabled || loading}
                  checked={selectedProviderIds.includes(p.provider_id)}
                  onChange={() => toggleProvider(p.provider_id)}
                />
                <span style={{ flex: 1 }}>
                  <strong>{p.display_name}</strong>
                  <div style={{ fontSize: 13, color: "#333" }}>
                    <code>{p.provider_id}</code> · type: {p.provider_type} · cost: {p.cost_category} · external
                    net: {p.requires_external_network ? "yes" : "no"}
                  </div>
                  <div style={{ fontSize: 13 }}>
                    <span style={{ color: p.enabled ? "green" : "#888" }}>
                      {p.enabled ? "Enabled" : "Disabled"}
                    </span>
                    {!p.configured ? <span> · not configured</span> : null}
                  </div>
                  {!p.enabled && p.disabled_reason ? (
                    <div style={{ fontSize: 12, color: "#666", marginTop: 4 }}>{p.disabled_reason}</div>
                  ) : null}
                </span>
              </label>
            </div>
          ))}
        </div>
        <div className="ec-actions" style={{ marginTop: 12 }}>
          <button type="button" className="ec-btn ec-btn-primary" onClick={onFanout} disabled={loading}>
            Run fanout
          </button>
        </div>
      </section>

      <section className="ec-card">
        <h2>Provider outputs</h2>
        {providerRuns.length === 0 ? (
          <p>No provider runs yet.</p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {providerRuns.map((pr) => (
              <div
                key={pr.id}
                style={{
                  border: "1px solid #ddd",
                  borderRadius: 6,
                  padding: 10,
                  background: pr.status === "error" ? "#fff5f5" : "#fafafa",
                }}
              >
                <div className="ec-row-tight" style={{ alignItems: "center" }}>
                  <strong>{pr.provider_id}</strong>
                  <span>({pr.provider_role})</span>
                  <span>{pr.status}</span>
                  {pr.latency_ms != null ? <span>{pr.latency_ms} ms</span> : null}
                  {pr.output ? (
                    <button
                      type="button"
                      className="ec-btn"
                      onClick={() => void copyText("output", pr.output ?? "", setError)}
                    >
                      Copy output
                    </button>
                  ) : null}
                  {pr.error ? (
                    <button
                      type="button"
                      className="ec-btn"
                      onClick={() => void copyText("error", pr.error ?? "", setError)}
                    >
                      Copy error
                    </button>
                  ) : null}
                </div>
                {pr.output ? (
                  <pre className="ec-pre">{pr.output}</pre>
                ) : null}
                {pr.error ? (
                  <pre className="ec-pre ec-pre-error">{pr.error}</pre>
                ) : null}
              </div>
            ))}
          </div>
        )}
        <div className="ec-actions" style={{ marginTop: 12 }}>
          <button type="button" className="ec-btn ec-btn-primary" onClick={onSynthesize} disabled={loading}>
            Synthesize provider outputs
          </button>
        </div>
      </section>

      {synthesis ? (
        <section className="ec-card">
          <h2>Synthesis</h2>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div>
              <strong>Best answer</strong>
              <pre className="ec-pre">{synthesis.best_answer}</pre>
            </div>
            <div>
              <strong>Why</strong>
              <pre className="ec-pre">{synthesis.why}</pre>
            </div>
            <div>
              <strong>Important disagreements</strong>
              <pre className="ec-pre">{synthesis.important_disagreements}</pre>
            </div>
            <div>
              <strong>Missing assumptions</strong>
              <pre className="ec-pre">{synthesis.missing_assumptions}</pre>
            </div>
            <div>
              <strong>Confidence</strong> — {synthesis.confidence}
            </div>
            <div>
              <strong>Evidence quality</strong> — {synthesis.evidence_quality}
            </div>
            <div>
              <strong>Risk</strong>
              <pre className="ec-pre">{synthesis.risk}</pre>
            </div>
            <div>
              <strong>Best next action</strong>
              <pre className="ec-pre">{synthesis.best_next_action}</pre>
            </div>
            <div>
              <strong>Compressed output type</strong> — {synthesis.compressed_output_type}
            </div>
            <button
              type="button"
              className="ec-btn"
              onClick={() =>
                void copyText(
                  "synthesis",
                  [
                    synthesis.best_answer,
                    synthesis.why,
                    synthesis.important_disagreements,
                    synthesis.missing_assumptions,
                    synthesis.confidence,
                    synthesis.evidence_quality,
                    synthesis.risk,
                    synthesis.best_next_action,
                  ].join("\n\n"),
                  setError,
                )
              }
            >
              Copy synthesis
            </button>
          </div>
        </section>
      ) : null}

      <section className="ec-card">
        <h2>Implementation Handoff</h2>
        <ImplementationHandoffPanel target={target} onTargetChange={setTarget} task={implementationTask} />
        <div className="ec-actions" style={{ marginTop: 10 }}>
          <button type="button" className="ec-btn" onClick={onGenerateImplementation} disabled={loading}>
            Generate Implementation Task
          </button>
        </div>
      </section>

      <section className="ec-card">
        <h2>Compression</h2>
        <button type="button" className="ec-btn" onClick={onCompress} disabled={loading}>
          Compress Run to Action
        </button>
        <CompressionPanel result={compression} />
      </section>

      <section className="ec-card">
        <h2>Artifacts</h2>
        <ul>
          {artifacts.map((artifact) => (
            <li key={artifact.id}>
              <strong>{artifact.artifact_type}</strong>: {artifact.title}
            </li>
          ))}
        </ul>
      </section>

      <RunReviewPanel
        runId={currentRunId}
        onError={setError}
        onAfterComplete={async () => {
          await refreshRuns();
          if (currentRunId) {
            const artifactList = await listArtifacts(currentRunId);
            setArtifacts(artifactList);
          }
        }}
      />

      <section className="ec-card">
        <h2>Export</h2>
        <div className="ec-export-actions">
          <button type="button" className="ec-btn" onClick={onExportMarkdown} disabled={loading}>
            Export Markdown
          </button>
          <button type="button" className="ec-btn" onClick={onExportJson} disabled={loading}>
            Export JSON
          </button>
        </div>
        {exportMarkdownText ? <pre className="ec-pre">{exportMarkdownText}</pre> : null}
        {exportJsonText ? <pre className="ec-pre">{exportJsonText}</pre> : null}
      </section>

      {error ? <p className="ec-error-banner">Error: {error}</p> : null}
    </main>
  );
}
