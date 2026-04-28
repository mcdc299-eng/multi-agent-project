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
import { SensitivitySelector } from "./components/SensitivitySelector";
import type {
  ArtifactRecord,
  AuthStatusResponse,
  ChatMode,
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

const CHAT_MODES: { value: ChatMode; label: string; hint: string }[] = [
  {
    value: "ask_individually",
    label: "Ask individually",
    hint: "Each agent answers alone. Use Ask agents to confer when you want a merged recommendation.",
  },
  {
    value: "confer_and_recommend",
    label: "Confer and recommend",
    hint: "Agents answer, then a joint recommendation is built automatically. For separate opposing views first, choose Debate options.",
  },
  {
    value: "debate_options",
    label: "Debate options",
    hint: "Agents will present different perspectives. Use Ask agents to confer when you want a final recommendation.",
  },
  {
    value: "solve_together",
    label: "Solve together",
    hint: "Like Confer: fanout then an automatic joint recommendation aimed at one coordinated plan.",
  },
];

function mapChatModeToRunType(mode: ChatMode): RunType {
  switch (mode) {
    case "ask_individually":
      return "research";
    case "confer_and_recommend":
      return "decision";
    case "debate_options":
      return "critique";
    case "solve_together":
      return "implementation";
    default:
      return "implementation";
  }
}

function shouldAutoConfer(mode: ChatMode): boolean {
  return mode === "confer_and_recommend" || mode === "solve_together";
}

const fmtDate = (value?: string | null) => {
  if (!value) {
    return "unknown";
  }
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString();
};

function runPreview(run: RunRecord, max = 72): string {
  const t = (run.raw_ask ?? "").trim().replace(/\s+/g, " ");
  if (!t) {
    return "(empty message)";
  }
  return t.length > max ? `${t.slice(0, max)}…` : t;
}

export default function App() {
  const [chatMode, setChatMode] = useState<ChatMode>("confer_and_recommend");
  const [rawAsk, setRawAsk] = useState("");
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
  const [savedJointMarkdown, setSavedJointMarkdown] = useState<string | null>(null);
  const [providerPolicy, setProviderPolicy] = useState<ProviderPolicyResponse | null>(null);
  const [externalProviderConfirm, setExternalProviderConfirm] = useState(false);
  const [pendingAgentSend, setPendingAgentSend] = useState(false);
  const [authStatus, setAuthStatus] = useState<AuthStatusResponse | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [loginUsername, setLoginUsername] = useState("");
  const [loginPassword, setLoginPassword] = useState("");

  const refreshRuns = async () => {
    const runList = await listRuns();
    setRuns(runList);
  };

  const providerDisplayName = (id: string) =>
    providers.find((p) => p.provider_id === id)?.display_name ?? id;

  const selectRun = async (run: RunRecord) => {
    setPendingAgentSend(false);
    setCurrentRunId(run.id);
    setReframe(null);
    setEditablePrompt(run.reframed_prompt ?? "");
    setProviderPolicy(null);
    setExportMarkdownText("");
    setExportJsonText("");
    setCompression(null);
    setImplementationTask(null);
    setSynthesis(null);
    setSavedJointMarkdown(null);
    setError(null);
    try {
      const [artifactList, pr] = await Promise.all([listArtifacts(run.id), listProviderRuns(run.id)]);
      setArtifacts(artifactList);
      setProviderRuns(pr);
      const synArt = artifactList.find((a) => a.artifact_type === "synthesis_summary");
      setSavedJointMarkdown(synArt?.content_markdown ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load selected chat");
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

  const buildRoles = (): Record<string, ProviderRole> =>
    Object.fromEntries(
      selectedProviderIds.map((id) => [
        id,
        providerRoles[id] ?? DEFAULT_FANOUT_ROLES[id] ?? "researcher",
      ]),
    ) as Record<string, ProviderRole>;

  const runFanoutAndMaybeConfer = async (runId: string, pol: ProviderPolicyResponse | null) => {
    const needsExternalConfirm =
      Boolean(pol?.requires_any_confirmation) &&
      selectedProviderIds.some(
        (id) => providers.find((p) => p.provider_id === id)?.requires_external_network,
      );
    if (needsExternalConfirm && !externalProviderConfirm) {
      setError(
        "Check the confirmation box for external agents, then tap Continue to agents.",
      );
      setPendingAgentSend(true);
      return false;
    }
    await fanoutRun(runId, selectedProviderIds, buildRoles(), {
      external_provider_confirmation: externalProviderConfirm,
    });
    const pr = await listProviderRuns(runId);
    setProviderRuns(pr);
    let artifactList = await listArtifacts(runId);
    setArtifacts(artifactList);
    if (shouldAutoConfer(chatMode)) {
      const okRuns = pr
        .filter((r) => (r.status === "success" || r.status === "ok") && r.output)
        .map((r) => r.id);
      try {
        const syn = await synthesizeRun(runId, okRuns.length > 0 ? okRuns : undefined);
        setSynthesis(syn);
        setSavedJointMarkdown(null);
        artifactList = await listArtifacts(runId);
        setArtifacts(artifactList);
      } catch (synErr) {
        setError(
          synErr instanceof Error
            ? synErr.message
            : "Joint recommendation could not be created. Try Ask agents to confer below.",
        );
      }
    } else {
      setSynthesis(null);
      setSavedJointMarkdown(null);
    }
    setPendingAgentSend(false);
    return true;
  };

  const onContinueToAgents = async () => {
    if (!currentRunId) {
      setError("No chat run selected.");
      return;
    }
    if (selectedProviderIds.length === 0) {
      setError("Select at least one agent.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      let pol: ProviderPolicyResponse | null = providerPolicy;
      try {
        pol = await fetchProviderPolicy(currentRunId, selectedProviderIds);
        setProviderPolicy(pol);
      } catch {
        pol = null;
      }
      await runFanoutAndMaybeConfer(currentRunId, pol);
      await refreshRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  const onSendToAgents = async () => {
    const message = rawAsk.trim();
    if (!message) {
      setError("Enter a message for your agents.");
      return;
    }
    if (selectedProviderIds.length === 0) {
      setError("Select at least one agent.");
      return;
    }
    setLoading(true);
    setError(null);
    setPendingAgentSend(false);
    setSynthesis(null);
    setSavedJointMarkdown(null);
    try {
      const run = await createRun({
        raw_ask: message,
        run_type: mapChatModeToRunType(chatMode),
        sensitivity,
      });
      setCurrentRunId(run.id);
      setProviderRuns([]);
      setImplementationTask(null);
      setCompression(null);
      setExportMarkdownText("");
      setExportJsonText("");
      setArtifacts([]);

      const reframed = await reframeRun(run.id);
      setReframe(reframed);
      setEditablePrompt(reframed.reframed_prompt);

      let pol: ProviderPolicyResponse | null = null;
      try {
        pol = await fetchProviderPolicy(run.id, selectedProviderIds);
        setProviderPolicy(pol);
      } catch {
        setProviderPolicy(null);
      }

      const ok = await runFanoutAndMaybeConfer(run.id, pol);
      if (ok) {
        setRawAsk("");
      }
      await refreshRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  const onConferOnRecommendation = async () => {
    if (!currentRunId) {
      setError("Send a message first.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const pr = providerRuns.length > 0 ? providerRuns : await listProviderRuns(currentRunId);
      setProviderRuns(pr);
      const okRuns = pr
        .filter((r) => (r.status === "success" || r.status === "ok") && r.output)
        .map((r) => r.id);
      const result = await synthesizeRun(
        currentRunId,
        okRuns.length > 0 ? okRuns : undefined,
      );
      setSynthesis(result);
      setSavedJointMarkdown(null);
      const artifactList = await listArtifacts(currentRunId);
      setArtifacts(artifactList);
      await refreshRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Joint recommendation failed");
    } finally {
      setLoading(false);
    }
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
        const list = await listProviders();
        setProviders(list);
        await refreshRuns();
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

  const onGenerateImplementation = async () => {
    if (!currentRunId) {
      setError("Select a chat run first.");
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
      setError("Select a chat run first.");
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

  const onReframe = async () => {
    if (!currentRunId) {
      setError("Select a chat run first.");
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

  const onExportMarkdown = async () => {
    if (!currentRunId) {
      setError("Select a chat run first.");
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
      setError("Select a chat run first.");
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
      setSavedJointMarkdown(null);
      setReframe(null);
      setImplementationTask(null);
      setCompression(null);
      setExportMarkdownText("");
      setExportJsonText("");
      setPendingAgentSend(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Logout failed");
    } finally {
      setLoading(false);
    }
  };

  const currentRun = currentRunId ? runs.find((r) => r.id === currentRunId) : undefined;
  const modeHint = CHAT_MODES.find((m) => m.value === chatMode)?.hint ?? "";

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
          <h1>Multi-Agent Chat</h1>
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
        <h1>Multi-Agent Chat</h1>
        <p className="ec-intro">
          Chat with multiple AI agents in one place. Compare their answers, let them confer, and get a joint
          recommendation.
        </p>
      </header>

      <section className="ec-card ec-access-panel" aria-label="Connection status">
        <h2>Access status</h2>
        <dl>
          <dt>API base URL</dt>
          <dd>
            <code>{getApiBaseUrl()}</code>
          </dd>
          <dt>Current chat</dt>
          <dd>
            {currentRunId ? <code>{currentRunId}</code> : <span className="ec-muted">None (send a message to start)</span>}
          </dd>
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

      <section className="ec-card ec-chat-composer">
        <h2>Message your agents</h2>
        <RawAskInput value={rawAsk} onChange={setRawAsk} />
        <div className="ec-row">
          <label className="ec-input-wrap ec-grow">
            <span className="ec-label">How should agents work together?</span>
            <select
              className="ec-select"
              value={chatMode}
              onChange={(e) => setChatMode(e.target.value as ChatMode)}
              disabled={loading}
              aria-label="Chat mode"
            >
              {CHAT_MODES.map((m) => (
                <option key={m.value} value={m.value}>
                  {m.label}
                </option>
              ))}
            </select>
          </label>
          <div className="ec-grow">
            <SensitivitySelector value={sensitivity} onChange={setSensitivity} />
          </div>
        </div>
        <p className="ec-help">{modeHint}</p>

        <h3 className="ec-subheading">Agents</h3>
        <p className="ec-help">
          Choose who answers. External agents need server configuration and may require confirmation below.
        </p>
        {providerPolicy && providerPolicy.requires_any_confirmation ? (
          <div className="ec-external-warn">
            <strong>External agents require confirmation</strong>
            <p>
              This sensitivity (<code>{providerPolicy.sensitivity}</code>) needs your OK before content goes to
              selected external providers.
            </p>
            <ul>
              {providerPolicy.decisions
                .filter((d) => d.requires_confirmation)
                .map((d) => (
                  <li key={d.provider_id}>
                    <code>{d.provider_id}</code> — {d.reason} ({d.warning_level})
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
              <span>I understand this sends this chat to the selected external AI providers.</span>
            </label>
          </div>
        ) : null}

        <div className="ec-provider-list ec-provider-list-chat">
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
                      <code>{p.provider_id}</code>
                    </span>
                  </div>
                </label>
                <div className="ec-provider-badges">
                  <span className={`ec-badge ${p.enabled ? "ec-badge-success" : "ec-badge-muted"}`}>
                    {p.enabled ? "ready" : "off"}
                  </span>
                  <span className={`ec-badge ${p.requires_external_network ? "ec-badge-warning" : "ec-badge-info"}`}>
                    {p.requires_external_network ? "External" : "Local/mock"}
                  </span>
                </div>
                {!p.enabled && p.disabled_reason ? <p className="ec-provider-note">{p.disabled_reason}</p> : null}
                <details className="ec-provider-role-details">
                  <summary>Role for fanout</summary>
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
                </details>
              </div>
            );
          })}
        </div>

        <div className="ec-actions">
          <button type="button" className="ec-btn ec-btn-primary" onClick={onSendToAgents} disabled={loading}>
            Send to agents
          </button>
          {pendingAgentSend ? (
            <button
              type="button"
              className="ec-btn ec-btn-secondary"
              onClick={onContinueToAgents}
              disabled={loading}
            >
              Continue to agents
            </button>
          ) : null}
        </div>
      </section>

      <section className="ec-card">
        <h2>This chat</h2>
        {!currentRunId ? (
          <p className="ec-muted">Send a message to see your question and agent replies here.</p>
        ) : (
          <div className="ec-chat-thread">
            <article className="ec-chat-bubble ec-chat-bubble-user">
              <div className="ec-chat-bubble-label">You</div>
              <div className="ec-chat-bubble-body">{currentRun?.raw_ask ?? "…"}</div>
            </article>

            {providerRuns.length === 0 ? (
              <p className="ec-muted">No agent replies yet for this chat.</p>
            ) : (
              <div className="ec-responses">
                {providerRuns.map((pr) => {
                  const cap = providers.find((x) => x.provider_id === pr.provider_id);
                  return (
                    <article
                      key={pr.id}
                      className={`ec-response-card ec-chat-agent-card ${pr.status === "error" ? "is-error" : "is-ok"}`}
                    >
                      <div className="ec-response-head">
                        <div className="ec-inline-row">
                          <strong>{providerDisplayName(pr.provider_id)}</strong>
                          <span className="ec-badge ec-badge-muted">{pr.provider_role}</span>
                          <span
                            className={`ec-badge ${pr.status === "error" ? "ec-badge-danger" : "ec-badge-success"}`}
                          >
                            {pr.status}
                          </span>
                          {cap ? (
                            <span
                              className={`ec-badge ${cap.requires_external_network ? "ec-badge-warning" : "ec-badge-info"}`}
                            >
                              {cap.requires_external_network ? "External" : "Local/mock"}
                            </span>
                          ) : null}
                          {pr.model ? <span className="ec-badge ec-badge-info">{pr.model}</span> : null}
                          {pr.latency_ms != null ? (
                            <span className="ec-badge ec-badge-muted">{pr.latency_ms} ms</span>
                          ) : null}
                        </div>
                        <div className="ec-inline-row">
                          {pr.output ? <CopyButton label="reply" text={pr.output} onError={setError} /> : null}
                          {pr.error ? <CopyButton label="error" text={pr.error} onError={setError} /> : null}
                        </div>
                      </div>
                      {pr.output ? <pre className="ec-pre">{pr.output}</pre> : null}
                      {pr.error ? <pre className="ec-pre ec-pre-error">{pr.error}</pre> : null}
                    </article>
                  );
                })}
              </div>
            )}

            <div className="ec-joint-panel">
              <h3 className="ec-subheading">Joint recommendation</h3>
              <p className="ec-help">
                Agents confer by merging successful replies. This appears automatically after Confer and recommend or
                Solve together; after Ask individually or Debate options, use Ask agents to confer.
              </p>
              {synthesis ? (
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
                  <div>
                    <strong>Risk</strong>
                    <pre className="ec-pre">{synthesis.risk}</pre>
                  </div>
                  <div>
                    <strong>Best next action</strong>
                    <pre className="ec-pre">{synthesis.best_next_action}</pre>
                  </div>
                  <p className="ec-muted">
                    Confidence: {synthesis.confidence} · Evidence: {synthesis.evidence_quality}
                  </p>
                  <CopyButton
                    label="joint recommendation"
                    text={[
                      synthesis.best_answer,
                      synthesis.why,
                      synthesis.important_disagreements,
                      synthesis.missing_assumptions,
                      synthesis.risk,
                      synthesis.best_next_action,
                    ].join("\n\n")}
                    onError={setError}
                  />
                </div>
              ) : savedJointMarkdown ? (
                <pre className="ec-pre">{savedJointMarkdown}</pre>
              ) : (
                <p className="ec-muted">No joint recommendation for this chat yet.</p>
              )}
              <div className="ec-actions">
                <button
                  type="button"
                  className="ec-btn ec-btn-secondary"
                  onClick={onConferOnRecommendation}
                  disabled={
                    loading ||
                    !currentRunId ||
                    !providerRuns.some(
                      (r) => (r.status === "success" || r.status === "ok") && r.output,
                    )
                  }
                >
                  Ask agents to confer
                </button>
              </div>
            </div>
          </div>
        )}
      </section>

      <section className="ec-card">
        <div className="ec-row ec-row-justify">
          <h2>Recent chats</h2>
          <button type="button" className="ec-btn ec-btn-secondary" onClick={refreshRuns} disabled={loading}>
            Refresh
          </button>
        </div>
        {runs.length === 0 ? (
          <p className="ec-muted">No saved chats yet.</p>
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
                  <span className="ec-run-preview">{runPreview(run)}</span>
                  <span className="ec-badge ec-badge-muted">{run.sensitivity}</span>
                  <span
                    className={`ec-badge ${run.completion_status === "open" ? "ec-badge-info" : "ec-badge-success"}`}
                  >
                    {run.completion_status}
                  </span>
                </span>
                <span className="ec-run-meta">{fmtDate(run.created_at)}</span>
              </button>
            ))}
          </div>
        )}
      </section>

      <details className="ec-card ec-advanced">
        <summary className="ec-advanced-summary">Advanced: execution tools, exports, run completion</summary>
        <p className="ec-help">
          Prompt editing, compression, implementation-task prompts, formal run completion, and exports. The main
          experience is chat above.
        </p>

        <h3 className="ec-subheading">Reframed prompt (optional edit)</h3>
        <ReframedPromptPanel reframe={reframe} editablePrompt={editablePrompt} onPromptChange={setEditablePrompt} />
        <div className="ec-actions">
          <button type="button" className="ec-btn ec-btn-secondary" onClick={onReframe} disabled={loading}>
            Reframe again
          </button>
        </div>

        <h3 className="ec-subheading">Implementation handoff (advanced)</h3>
        <ImplementationHandoffPanel target={target} onTargetChange={setTarget} task={implementationTask} />
        <div className="ec-actions">
          <button
            type="button"
            className="ec-btn ec-btn-secondary"
            onClick={onGenerateImplementation}
            disabled={loading}
          >
            Generate implementation task
          </button>
          <button type="button" className="ec-btn ec-btn-secondary" onClick={onCompress} disabled={loading}>
            Compress run to action
          </button>
        </div>
        <CompressionPanel result={compression} />

        <h3 className="ec-subheading">Artifacts</h3>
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

        <h3 className="ec-subheading">Export</h3>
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
      </details>

      {error ? <p className="ec-error-banner">Error: {error}</p> : null}
    </main>
  );
}
