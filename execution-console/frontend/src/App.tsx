import { useEffect, useState } from "react";

import {
  compressPersistedRun,
  createRun,
  exportRunJson,
  exportRunMarkdown,
  fanoutRun,
  fetchProviderPolicy,
  generatePersistedImplementationTask,
  getApiBaseUrl,
  getAuthStatus,
  listArtifacts,
  listProviderRuns,
  listProviders,
  listRuns,
  login,
  logout,
  reframeRun,
  synthesizeRun,
} from "./api";
import { CompressionPanel } from "./components/CompressionPanel";
import { CopyButton } from "./components/CopyButton";
import { ImplementationHandoffPanel } from "./components/ImplementationHandoffPanel";
import { RawAskInput } from "./components/RawAskInput";
import { ReframedPromptPanel } from "./components/ReframedPromptPanel";
import { RunReviewPanel } from "./components/RunReviewPanel";
import { RunTypeSelector } from "./components/RunTypeSelector";
import { SensitivitySelector } from "./components/SensitivitySelector";
import type {
  ArtifactRecord,
  AuthStatusResponse,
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

const PROVIDER_ROLES: ProviderRole[] = [
  "architect",
  "critic",
  "implementer",
  "researcher",
  "synthesizer",
  "alternative_perspective",
];

const WORKFLOW = [
  "1. Capture",
  "2. Reframe",
  "3. Compare",
  "4. Synthesize",
  "5. Act",
  "6. Complete",
  "7. Export",
];

const fmtDate = (value?: string | null) => {
  if (!value) {
    return "unknown";
  }
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString();
};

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
  const [providerRoles, setProviderRoles] = useState<Record<string, ProviderRole>>({});
  const [providerRuns, setProviderRuns] = useState<ProviderRunRecord[]>([]);
  const [synthesis, setSynthesis] = useState<SynthesisResponse | null>(null);
  const [providerPolicy, setProviderPolicy] = useState<ProviderPolicyResponse | null>(null);
  const [externalProviderConfirm, setExternalProviderConfirm] = useState(false);
  const [authStatus, setAuthStatus] = useState<AuthStatusResponse | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [loginUsername, setLoginUsername] = useState("");
  const [loginPassword, setLoginPassword] = useState("");

  const refreshRuns = async () => {
    const runList = await listRuns();
    setRuns(runList);
  };

  const selectRun = async (run: RunRecord) => {
    setCurrentRunId(run.id);
    setReframe(null);
    setEditablePrompt(run.reframed_prompt ?? "");
    setProviderPolicy(null);
    setExportMarkdownText("");
    setExportJsonText("");
    setCompression(null);
    setImplementationTask(null);
    setSynthesis(null);
    try {
      const [artifactList, pr] = await Promise.all([listArtifacts(run.id), listProviderRuns(run.id)]);
      setArtifacts(artifactList);
      setProviderRuns(pr);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load selected run details");
    }
  };

  const toggleProvider = (id: string) => {
    const cap = providers.find((p) => p.provider_id === id);
    if (cap && !cap.enabled) {
      return;
    }
    setSelectedProviderIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
    setProviderRoles((prev) => ({
      ...prev,
      [id]: prev[id] ?? DEFAULT_FANOUT_ROLES[id] ?? "researcher",
    }));
  };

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
        const [list] = await Promise.all([listProviders(), refreshRuns()]);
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

  const onCreateRun = async () => {
    setLoading(true);
    setError(null);
    try {
      const run = await createRun({ raw_ask: rawAsk, run_type: runType, sensitivity });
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

  const onFanout = async () => {
    if (!currentRunId) {
      setError("Create a run first.");
      return;
    }
    if (selectedProviderIds.length === 0) {
      setError("Select at least one provider.");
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
        selectedProviderIds.map((id) => [
          id,
          providerRoles[id] ?? DEFAULT_FANOUT_ROLES[id] ?? "researcher",
        ]),
      ) as Record<string, ProviderRole>;
      await fanoutRun(currentRunId, selectedProviderIds, roles, {
        external_provider_confirmation: externalProviderConfirm,
      });
      const [pr, artifactList] = await Promise.all([
        listProviderRuns(currentRunId),
        listArtifacts(currentRunId),
      ]);
      setProviderRuns(pr);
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
      const result = await synthesizeRun(currentRunId, okRuns.length > 0 ? okRuns : undefined);
      setSynthesis(result);
      const artifactList = await listArtifacts(currentRunId);
      setArtifacts(artifactList);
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
          <p className="ec-muted">Loading authentication status...</p>
        </section>
      </main>
    );
  }

  if (authStatus?.auth_enabled && !authStatus.authenticated) {
    return (
      <main className="ec-app">
        <header className="ec-header">
          <h1>Multi-Agent Execution Console</h1>
        </header>
        <section className="ec-card">
          <h2>Sign In</h2>
          {authStatus.misconfigured ? (
            <p className="ec-error-banner">
              Auth is enabled but misconfigured: {authStatus.config_error || "missing required values"}.
            </p>
          ) : (
            <>
              <p className="ec-muted">Single-user authentication is enabled for this instance.</p>
              <label className="ec-input-wrap">
                <span className="ec-label">Username</span>
                <input
                  className="ec-input"
                  value={loginUsername}
                  onChange={(e) => setLoginUsername(e.target.value)}
                  disabled={loading}
                />
              </label>
              <label className="ec-input-wrap">
                <span className="ec-label">Password</span>
                <input
                  type="password"
                  className="ec-input"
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
      <header className="ec-header">
        <h1>Multi-Agent Execution Console</h1>
        <p className="ec-intro">
          A guided, local-first workflow for fanout, synthesis, implementation handoff, and run completion.
        </p>
      </header>

      <section className="ec-card ec-access-panel" aria-label="Connection status">
        <h2>Access Status</h2>
        <dl>
          <dt>API base URL</dt>
          <dd>
            <code>{getApiBaseUrl()}</code>
          </dd>
          <dt>Current run</dt>
          <dd>{currentRunId ? <code>{currentRunId}</code> : <span className="ec-muted">None selected</span>}</dd>
          <dt>Auth</dt>
          <dd>
            {authStatus?.auth_enabled ? (
              <span className="ec-inline-row">
                <span>enabled{authStatus.username ? ` (${authStatus.username})` : ""}</span>
                <button type="button" className="ec-btn ec-btn-secondary" onClick={onLogout} disabled={loading}>
                  Logout
                </button>
              </span>
            ) : (
              "disabled (local development mode)"
            )}
          </dd>
        </dl>
        <p className="ec-access-warn">
          Private/LAN use only. Keep behind trusted network controls; do not port-forward publicly.
        </p>
      </section>

      <section className="ec-card">
        <h2>Workflow</h2>
        <div className="ec-steps">
          {WORKFLOW.map((step, index) => (
            <span key={step} className={`ec-step ${index === 0 ? "is-active" : ""}`}>
              {step}
            </span>
          ))}
        </div>
      </section>

      <section className="ec-card">
        <h2>Step 1: Create Run</h2>
        <RawAskInput value={rawAsk} onChange={setRawAsk} />
        <div className="ec-row">
          <RunTypeSelector value={runType} onChange={setRunType} />
          <SensitivitySelector value={sensitivity} onChange={setSensitivity} />
        </div>
        <div className="ec-actions">
          <button type="button" className="ec-btn ec-btn-primary" onClick={onCreateRun} disabled={loading}>
            Create Run
          </button>
        </div>
      </section>

      <section className="ec-card">
        <div className="ec-row ec-row-justify">
          <h2>Run History</h2>
          <button type="button" className="ec-btn ec-btn-secondary" onClick={refreshRuns} disabled={loading}>
            Refresh
          </button>
        </div>
        {runs.length === 0 ? (
          <p className="ec-muted">No runs yet.</p>
        ) : (
          <div className="ec-run-history">
            {runs.map((run) => (
              <button
                type="button"
                key={run.id}
                className={`ec-run-item ${run.id === currentRunId ? "is-selected" : ""}`}
                onClick={() => void selectRun(run)}
              >
                <span className="ec-run-main">
                  <strong>{run.run_type}</strong>
                  <span className="ec-badge ec-badge-muted">{run.sensitivity}</span>
                  <span className={`ec-badge ${run.completion_status === "open" ? "ec-badge-info" : "ec-badge-success"}`}>
                    {run.completion_status}
                  </span>
                </span>
                <span className="ec-run-meta">{fmtDate(run.created_at)}</span>
              </button>
            ))}
          </div>
        )}
      </section>

      <section className="ec-card">
        <h2>Step 2: Reframe</h2>
        <ReframedPromptPanel reframe={reframe} editablePrompt={editablePrompt} onPromptChange={setEditablePrompt} />
        <div className="ec-actions">
          <button type="button" className="ec-btn ec-btn-secondary" onClick={onReframe} disabled={loading}>
            Reframe Run
          </button>
        </div>
      </section>

      <section className="ec-card">
        <h2>Step 3: Select Providers + Fanout</h2>
        <p className="ec-help">
          Disabled providers are visible for transparency but cannot be selected until server-side configuration is enabled.
        </p>
        {providerPolicy && providerPolicy.requires_any_confirmation ? (
          <div className="ec-external-warn">
            <strong>External provider confirmation required</strong>
            <p>
              This run sensitivity (<code>{providerPolicy.sensitivity}</code>) requires explicit confirmation before
              sending content to selected external providers.
            </p>
            <ul>
              {providerPolicy.decisions
                .filter((d) => d.requires_confirmation)
                .map((d) => (
                  <li key={d.provider_id}>
                    <code>{d.provider_id}</code> - {d.reason} ({d.warning_level})
                  </li>
                ))}
            </ul>
            <label className="ec-confirm-check">
              <input
                type="checkbox"
                checked={externalProviderConfirm}
                onChange={(e) => setExternalProviderConfirm(e.target.checked)}
                disabled={loading}
              />
              <span>I understand this sends run content to selected external AI providers.</span>
            </label>
          </div>
        ) : null}
        <div className="ec-provider-list">
          {providers.map((p) => {
            const selected = selectedProviderIds.includes(p.provider_id);
            return (
              <div
                key={p.provider_id}
                className={`ec-provider-card ${p.enabled ? "ec-provider-card-enabled" : "ec-provider-card-disabled"} ${selected ? "is-selected" : ""}`}
              >
                <label className="ec-provider-head">
                  <input
                    type="checkbox"
                    disabled={!p.enabled || loading}
                    checked={selected}
                    onChange={() => toggleProvider(p.provider_id)}
                  />
                  <div className="ec-provider-title">
                    <strong>{p.display_name}</strong>
                    <span className="ec-provider-meta">
                      <code>{p.provider_id}</code> · {p.provider_type}
                    </span>
                  </div>
                </label>
                <div className="ec-provider-badges">
                  <span className={`ec-badge ${p.enabled ? "ec-badge-success" : "ec-badge-muted"}`}>
                    {p.enabled ? "enabled" : "disabled"}
                  </span>
                  <span className={`ec-badge ${p.configured ? "ec-badge-info" : "ec-badge-warning"}`}>
                    {p.configured ? "configured" : "not configured"}
                  </span>
                  <span className={`ec-badge ${p.requires_external_network ? "ec-badge-warning" : "ec-badge-info"}`}>
                    {p.requires_external_network ? "External" : "Local/mock"}
                  </span>
                </div>
                {!p.enabled && p.disabled_reason ? <p className="ec-provider-note">{p.disabled_reason}</p> : null}
                <label className="ec-input-wrap">
                  <span className="ec-label">Assigned role</span>
                  <select
                    className="ec-select"
                    value={providerRoles[p.provider_id] ?? DEFAULT_FANOUT_ROLES[p.provider_id] ?? "researcher"}
                    onChange={(e) =>
                      setProviderRoles((prev) => ({
                        ...prev,
                        [p.provider_id]: e.target.value as ProviderRole,
                      }))
                    }
                    disabled={loading || !p.enabled}
                  >
                    {PROVIDER_ROLES.map((role) => (
                      <option key={role} value={role}>
                        {role}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            );
          })}
        </div>
        <div className="ec-actions">
          <button type="button" className="ec-btn ec-btn-primary" onClick={onFanout} disabled={loading}>
            Run Fanout
          </button>
        </div>
      </section>

      <section className="ec-card">
        <h2>Provider Responses</h2>
        {providerRuns.length === 0 ? (
          <p className="ec-muted">No provider runs yet.</p>
        ) : (
          <div className="ec-responses">
            {providerRuns.map((pr) => (
              <article key={pr.id} className={`ec-response-card ${pr.status === "error" ? "is-error" : "is-ok"}`}>
                <div className="ec-response-head">
                  <div className="ec-inline-row">
                    <strong>{pr.provider_id}</strong>
                    <span className="ec-badge ec-badge-muted">{pr.provider_role}</span>
                    <span className={`ec-badge ${pr.status === "error" ? "ec-badge-danger" : "ec-badge-success"}`}>
                      {pr.status}
                    </span>
                    {pr.model ? <span className="ec-badge ec-badge-info">{pr.model}</span> : null}
                    {pr.latency_ms != null ? <span className="ec-badge ec-badge-muted">{pr.latency_ms} ms</span> : null}
                  </div>
                  <div className="ec-inline-row">
                    {pr.output ? <CopyButton label="output" text={pr.output} onError={setError} /> : null}
                    {pr.error ? <CopyButton label="error" text={pr.error} onError={setError} /> : null}
                  </div>
                </div>
                {pr.output ? <pre className="ec-pre">{pr.output}</pre> : null}
                {pr.error ? <pre className="ec-pre ec-pre-error">{pr.error}</pre> : null}
              </article>
            ))}
          </div>
        )}
        <div className="ec-actions">
          <button type="button" className="ec-btn ec-btn-primary" onClick={onSynthesize} disabled={loading}>
            Step 4: Synthesize + Compress
          </button>
        </div>
      </section>

      {synthesis ? (
        <section className="ec-card">
          <h2>Step 4: Synthesis Result</h2>
          <div className="ec-stack">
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
            <p>
              <strong>Confidence:</strong> {synthesis.confidence} · <strong>Evidence:</strong>{" "}
              {synthesis.evidence_quality}
            </p>
            <div>
              <strong>Risk</strong>
              <pre className="ec-pre">{synthesis.risk}</pre>
            </div>
            <div>
              <strong>Best next action</strong>
              <pre className="ec-pre">{synthesis.best_next_action}</pre>
            </div>
            <p>
              <strong>Compressed output type:</strong> {synthesis.compressed_output_type}
            </p>
            <CopyButton
              label="synthesis"
              text={[
                synthesis.best_answer,
                synthesis.why,
                synthesis.important_disagreements,
                synthesis.missing_assumptions,
                synthesis.confidence,
                synthesis.evidence_quality,
                synthesis.risk,
                synthesis.best_next_action,
              ].join("\n\n")}
              onError={setError}
            />
          </div>
        </section>
      ) : null}

      <section className="ec-card">
        <h2>Step 5: Implementation Task</h2>
        <ImplementationHandoffPanel target={target} onTargetChange={setTarget} task={implementationTask} />
        <div className="ec-actions">
          <button type="button" className="ec-btn ec-btn-secondary" onClick={onGenerateImplementation} disabled={loading}>
            Generate Implementation Task
          </button>
          <button type="button" className="ec-btn ec-btn-secondary" onClick={onCompress} disabled={loading}>
            Compress Run to Action
          </button>
        </div>
        <CompressionPanel result={compression} />
      </section>

      <section className="ec-card">
        <h2>Artifacts</h2>
        {artifacts.length === 0 ? (
          <p className="ec-muted">No artifacts yet.</p>
        ) : (
          <ul className="ec-artifact-list">
            {artifacts.map((artifact) => (
              <li key={artifact.id}>
                <strong>{artifact.artifact_type}</strong>: {artifact.title}
              </li>
            ))}
          </ul>
        )}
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
        <h2>Step 7: Export</h2>
        <div className="ec-export-actions">
          <button type="button" className="ec-btn ec-btn-secondary" onClick={onExportMarkdown} disabled={loading}>
            Export Markdown
          </button>
          <button type="button" className="ec-btn ec-btn-secondary" onClick={onExportJson} disabled={loading}>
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
