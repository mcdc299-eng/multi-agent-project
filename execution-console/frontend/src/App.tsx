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

const AGENT_PRESETS: { key: string; label: string; providerIds: string[] }[] = [
  {
    key: "balanced",
    label: "Balanced trio",
    providerIds: ["mock_architect", "mock_critic", "mock_implementer"],
  },
  {
    key: "architect_critic",
    label: "Architect + critic",
    providerIds: ["mock_architect", "mock_critic"],
  },
  {
    key: "all_mocks",
    label: "All mock agents",
    providerIds: ["mock_architect", "mock_critic", "mock_implementer", "mock_faulty"],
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
    return "";
  }
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" });
};

function runPreview(run: RunRecord, max = 56): string {
  const t = (run.raw_ask ?? "").trim().replace(/\s+/g, " ");
  if (!t) {
    return "New message";
  }
  return t.length > max ? `${t.slice(0, max)}…` : t;
}

function runTypeLabel(runType: RunType): string {
  switch (runType) {
    case "research":
      return "Individual";
    case "critique":
      return "Debate";
    case "decision":
      return "Confer";
    case "implementation":
      return "Solve";
    default:
      return runType;
  }
}

function completionLabel(status: string): string {
  if (status === "open") {
    return "Open";
  }
  if (status === "completed") {
    return "Done";
  }
  if (status === "deferred") {
    return "Deferred";
  }
  return status;
}

function apiBaseShort(): string {
  const u = getApiBaseUrl();
  try {
    const url = new URL(u);
    return `${url.hostname}:${url.port || (url.protocol === "https:" ? "443" : "80")}`;
  } catch {
    return u.length > 28 ? `${u.slice(0, 26)}…` : u;
  }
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
  const [agentPresetKey, setAgentPresetKey] = useState<string>("balanced");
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

  const onNewChat = () => {
    setCurrentRunId(null);
    setProviderRuns([]);
    setSynthesis(null);
    setSavedJointMarkdown(null);
    setReframe(null);
    setEditablePrompt("");
    setArtifacts([]);
    setProviderPolicy(null);
    setPendingAgentSend(false);
    setError(null);
    setExportMarkdownText("");
    setExportJsonText("");
    setImplementationTask(null);
    setCompression(null);
    setRawAsk("");
  };

  const applyAgentPreset = (key: string) => {
    setAgentPresetKey(key);
    if (key === "custom") {
      return;
    }
    const preset = AGENT_PRESETS.find((p) => p.key === key);
    if (!preset) {
      return;
    }
    const enabledIds = preset.providerIds.filter(
      (id) => providers.find((p) => p.provider_id === id)?.enabled !== false,
    );
    setSelectedProviderIds(enabledIds.length > 0 ? enabledIds : [...preset.providerIds]);
  };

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
      setError(err instanceof Error ? err.message : "Failed to load this chat");
    }
  };

  const toggleProvider = (id: string) => {
    const cap = providers.find((p) => p.provider_id === id);
    if (cap && !cap.enabled) {
      return;
    }
    setAgentPresetKey("custom");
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
      setError("Confirm external agents in Agent settings, then use Continue to agents.");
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
            : "Joint recommendation could not be created. Try Ask agents to confer.",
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
      setError("Start a chat first.");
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
      setError("Enter a message.");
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
      setError(err instanceof Error ? err.message : "Could not create joint recommendation");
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
        setError(err instanceof Error ? err.message : "Failed to load agents");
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
      setError("Open or start a chat first.");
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
      setError("Open or start a chat first.");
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
      setError("Open or start a chat first.");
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
      setError("Open or start a chat first.");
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
      setError("Open or start a chat first.");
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
      onNewChat();
      setRuns([]);
      setPendingAgentSend(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Logout failed");
    } finally {
      setLoading(false);
    }
  };

  const currentRun = currentRunId ? runs.find((r) => r.id === currentRunId) : undefined;
  const modeHint = CHAT_MODES.find((m) => m.value === chatMode)?.hint ?? "";
  const selectedAgentCount = selectedProviderIds.length;

  if (authLoading) {
    return (
      <div className="ec-shell ec-shell-loading">
        <p className="ec-muted">Loading…</p>
      </div>
    );
  }

  if (authStatus?.auth_enabled && !authStatus.authenticated) {
    return (
      <div className="ec-shell ec-login">
        <div className="ec-login-card">
          <h1 className="ec-login-title">Multi-Agent Chat</h1>
          <p className="ec-muted">Sign in to continue.</p>
          {authStatus.misconfigured ? (
            <p className="ec-error-banner">
              Auth is enabled but misconfigured: {authStatus.config_error || "missing required values"}.
            </p>
          ) : (
            <>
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
              <button type="button" className="ec-btn ec-btn-primary ec-btn-block" onClick={onLogin} disabled={loading}>
                Log in
              </button>
            </>
          )}
          {error ? <p className="ec-error-banner">{error}</p> : null}
        </div>
      </div>
    );
  }

  return (
    <div className="ec-shell">
      <aside className="ec-sidebar" aria-label="Navigation">
        <div className="ec-sidebar-brand">Multi-Agent Chat</div>
        <button type="button" className="ec-btn ec-btn-primary ec-btn-sidebar-primary" onClick={onNewChat}>
          New chat
        </button>
        <button
          type="button"
          className="ec-btn ec-btn-ghost ec-btn-sidebar-secondary"
          onClick={() => void refreshRuns()}
          disabled={loading}
        >
          Refresh list
        </button>

        <nav className="ec-sidebar-chats" aria-label="Recent chats">
          {runs.length === 0 ? (
            <p className="ec-sidebar-empty">No chats yet</p>
          ) : (
            runs.map((run) => (
              <button
                type="button"
                key={run.id}
                className={`ec-sidebar-chat-item ${run.id === currentRunId ? "is-active" : ""}`}
                onClick={() => void selectRun(run)}
              >
                <span className="ec-sidebar-chat-preview">{runPreview(run)}</span>
                <span className="ec-sidebar-chat-meta">
                  <span className="ec-pill ec-pill-muted">{runTypeLabel(run.run_type)}</span>
                  <span className="ec-pill ec-pill-soft">{completionLabel(run.completion_status)}</span>
                </span>
                {fmtDate(run.created_at) ? (
                  <span className="ec-sidebar-chat-time">{fmtDate(run.created_at)}</span>
                ) : null}
              </button>
            ))
          )}
        </nav>

        <div className="ec-sidebar-footer">
          <div className="ec-sidebar-account">
            {authStatus?.auth_enabled ? (
              <>
                <span className="ec-sidebar-account-user" title={authStatus.username ?? ""}>
                  {authStatus.username ?? "Signed in"}
                </span>
                <button type="button" className="ec-btn ec-btn-ghost ec-btn-tiny" onClick={onLogout} disabled={loading}>
                  Log out
                </button>
              </>
            ) : (
              <span className="ec-muted ec-sidebar-account-local">Local session</span>
            )}
          </div>
          <div className="ec-sidebar-api" title={getApiBaseUrl()}>
            API · {apiBaseShort()}
          </div>
          <p className="ec-sidebar-warn">Private / LAN only — do not expose publicly.</p>
        </div>
      </aside>

      <div className="ec-main">
        <div className="ec-main-inner">
          <div className="ec-conversation-scroll">
            {!currentRunId ? (
              <div className="ec-empty-state">
                <h2 className="ec-empty-title">What should the agents help with?</h2>
                <p className="ec-empty-sub">
                  Ask once, compare multiple perspectives, and let the agents confer on a recommendation.
                </p>
                <ul className="ec-empty-examples">
                  <li>Compare two implementation approaches</li>
                  <li>Debate the risks in this plan</li>
                  <li>Help me solve a design problem</li>
                  <li>What am I missing?</li>
                </ul>
              </div>
            ) : (
              <div className="ec-conversation-col">
                <article className="ec-msg ec-msg-user">
                  <div className="ec-msg-label">You</div>
                  <div className="ec-msg-body">{currentRun?.raw_ask ?? "…"}</div>
                </article>

                {providerRuns.length === 0 ? (
                  <p className="ec-muted ec-conversation-wait">Waiting for agent replies…</p>
                ) : (
                  <div className="ec-agent-group">
                    <div className="ec-msg-label ec-msg-label-agents">Agents</div>
                    {providerRuns.map((pr) => {
                      const cap = providers.find((x) => x.provider_id === pr.provider_id);
                      const isErr = pr.status === "error";
                      return (
                        <article
                          key={pr.id}
                          className={`ec-msg ec-msg-agent ${isErr ? "is-error" : ""}`}
                        >
                          <div className="ec-msg-agent-head">
                            <strong className="ec-msg-agent-name">{providerDisplayName(pr.provider_id)}</strong>
                            <span className="ec-pill ec-pill-muted">{pr.provider_role}</span>
                            <span className={`ec-pill ${isErr ? "ec-pill-danger" : "ec-pill-success"}`}>
                              {isErr ? "Issue" : "OK"}
                            </span>
                            {cap ? (
                              <span className={`ec-pill ${cap.requires_external_network ? "ec-pill-warn" : "ec-pill-info"}`}>
                                {cap.requires_external_network ? "External" : "Local"}
                              </span>
                            ) : null}
                            <div className="ec-msg-agent-actions">
                              {pr.output ? <CopyButton label="reply" text={pr.output} onError={setError} /> : null}
                              {pr.error ? <CopyButton label="error" text={pr.error} onError={setError} /> : null}
                            </div>
                          </div>
                          <details className="ec-msg-details">
                            <summary>Technical details</summary>
                            <span className="ec-msg-details-inner">
                              Status: {pr.status}
                              {pr.model ? ` · Model: ${pr.model}` : ""}
                              {pr.latency_ms != null ? ` · ${pr.latency_ms} ms` : ""}
                            </span>
                          </details>
                          {pr.output ? <pre className="ec-msg-pre">{pr.output}</pre> : null}
                          {pr.error ? (
                            <pre className="ec-msg-pre ec-msg-pre-error">{pr.error}</pre>
                          ) : null}
                        </article>
                      );
                    })}
                  </div>
                )}

                <section className="ec-joint-card">
                  <div className="ec-msg-label ec-msg-label-joint">Joint recommendation</div>
                  <p className="ec-help ec-joint-help">
                    Agents confer by merging successful replies. Shown automatically for Confer and recommend and
                    Solve together; otherwise use Ask agents to confer.
                  </p>
                  {synthesis ? (
                    <div className="ec-joint-body">
                      <section className="ec-joint-block">
                        <h4 className="ec-joint-h">Recommendation</h4>
                        <pre className="ec-msg-pre">{synthesis.best_answer}</pre>
                      </section>
                      <section className="ec-joint-block">
                        <h4 className="ec-joint-h">Why</h4>
                        <pre className="ec-msg-pre">{synthesis.why}</pre>
                      </section>
                      <section className="ec-joint-block">
                        <h4 className="ec-joint-h">Disagreements</h4>
                        <pre className="ec-msg-pre">{synthesis.important_disagreements}</pre>
                      </section>
                      <section className="ec-joint-block">
                        <h4 className="ec-joint-h">Missing assumptions</h4>
                        <pre className="ec-msg-pre">{synthesis.missing_assumptions}</pre>
                      </section>
                      <section className="ec-joint-block">
                        <h4 className="ec-joint-h">Risk</h4>
                        <pre className="ec-msg-pre">{synthesis.risk}</pre>
                      </section>
                      <section className="ec-joint-block">
                        <h4 className="ec-joint-h">Next step</h4>
                        <pre className="ec-msg-pre">{synthesis.best_next_action}</pre>
                      </section>
                      <details className="ec-msg-details">
                        <summary>Confidence &amp; evidence</summary>
                        <p className="ec-muted">
                          {synthesis.confidence} · {synthesis.evidence_quality}
                        </p>
                      </details>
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
                    <pre className="ec-msg-pre">{savedJointMarkdown}</pre>
                  ) : (
                    <p className="ec-muted">No joint recommendation yet.</p>
                  )}
                  <button
                    type="button"
                    className="ec-btn ec-btn-secondary ec-btn-confer"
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
                </section>
              </div>
            )}
          </div>

          <div className="ec-footer-stack">
            {error ? <div className="ec-error-banner ec-error-sticky">{error}</div> : null}

            <details className="ec-advanced-tools">
              <summary className="ec-advanced-tools-summary">Advanced tools</summary>
              <div className="ec-advanced-tools-body">
                <p className="ec-help">
                  Structured prompt, compression, handoff prompts, formal completion, and exports. Internal identifiers
                  may appear in exports.
                </p>
                <h3 className="ec-advanced-h">Prompt (reframed)</h3>
                <ReframedPromptPanel
                  reframe={reframe}
                  editablePrompt={editablePrompt}
                  onPromptChange={setEditablePrompt}
                />
                <div className="ec-actions">
                  <button type="button" className="ec-btn ec-btn-secondary" onClick={onReframe} disabled={loading}>
                    Regenerate structured prompt
                  </button>
                </div>
                <h3 className="ec-advanced-h">Implementation handoff</h3>
                <ImplementationHandoffPanel target={target} onTargetChange={setTarget} task={implementationTask} />
                <div className="ec-actions">
                  <button
                    type="button"
                    className="ec-btn ec-btn-secondary"
                    onClick={onGenerateImplementation}
                    disabled={loading}
                  >
                    Generate handoff prompt
                  </button>
                  <button type="button" className="ec-btn ec-btn-secondary" onClick={onCompress} disabled={loading}>
                    Compress to action summary
                  </button>
                </div>
                <CompressionPanel result={compression} />
                <h3 className="ec-advanced-h">Saved outputs list</h3>
                {artifacts.length === 0 ? (
                  <p className="ec-muted">None yet.</p>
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
                <h3 className="ec-advanced-h">Export</h3>
                <div className="ec-export-actions">
                  <button type="button" className="ec-btn ec-btn-secondary" onClick={onExportMarkdown} disabled={loading}>
                    Export Markdown
                  </button>
                  <button type="button" className="ec-btn ec-btn-secondary" onClick={onExportJson} disabled={loading}>
                    Export JSON
                  </button>
                </div>
                {exportMarkdownText ? <pre className="ec-msg-pre">{exportMarkdownText}</pre> : null}
                {exportJsonText ? <pre className="ec-msg-pre">{exportJsonText}</pre> : null}
                {currentRunId ? (
                  <p className="ec-help ec-internal-id" title={currentRunId}>
                    Internal id: <code>{currentRunId}</code>
                  </p>
                ) : null}
              </div>
            </details>

            <div className="ec-composer">
              <RawAskInput
                value={rawAsk}
                onChange={setRawAsk}
                label="Message"
                hideLabel
                helperText={null}
                placeholder="Message the agents…"
                className="ec-composer-textarea"
              />
              <p className="ec-composer-hint">{modeHint}</p>
              <div className="ec-composer-controls">
                <label className="ec-input-wrap ec-composer-field">
                  <span className="ec-label ec-label-compact">Mode</span>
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
                <label className="ec-input-wrap ec-composer-field">
                  <span className="ec-label ec-label-compact">Agent preset</span>
                  <select
                    className="ec-select"
                    value={agentPresetKey}
                    onChange={(e) => applyAgentPreset(e.target.value)}
                    disabled={loading}
                    aria-label="Agent preset"
                  >
                    {AGENT_PRESETS.map((p) => (
                      <option key={p.key} value={p.key}>
                        {p.label}
                      </option>
                    ))}
                    <option value="custom">Custom ({selectedAgentCount} selected)</option>
                  </select>
                </label>
                <div className="ec-composer-field ec-composer-sensitivity">
                  <SensitivitySelector value={sensitivity} onChange={setSensitivity} compact />
                </div>
              </div>

              <details className="ec-agent-settings">
                <summary className="ec-agent-settings-summary">
                  Agent settings
                  <span className="ec-agent-settings-count">{selectedAgentCount} selected</span>
                </summary>
                <div className="ec-agent-settings-body">
                  {providerPolicy && providerPolicy.requires_any_confirmation ? (
                    <div className="ec-external-warn">
                      <strong>External agents need confirmation</strong>
                      <p>
                        This sensitivity (<code>{providerPolicy.sensitivity}</code>) requires your confirmation before
                        content is sent to selected external agents.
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
                        <span>I understand this sends this message to the selected external AI agents.</span>
                      </label>
                    </div>
                  ) : null}
                  <div className="ec-provider-list ec-provider-list-compact">
                    {providers.map((p) => {
                      const selected = selectedProviderIds.includes(p.provider_id);
                      return (
                        <div
                          key={p.provider_id}
                          className={`ec-provider-card ${p.enabled ? "" : "is-disabled"} ${selected ? "is-selected" : ""}`}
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
                            <span className={`ec-pill ${p.enabled ? "ec-pill-success" : "ec-pill-muted"}`}>
                              {p.enabled ? "Ready" : "Off"}
                            </span>
                            <span className={`ec-pill ${p.requires_external_network ? "ec-pill-warn" : "ec-pill-info"}`}>
                              {p.requires_external_network ? "External" : "Local"}
                            </span>
                          </div>
                          {!p.enabled && p.disabled_reason ? (
                            <p className="ec-provider-note">{p.disabled_reason}</p>
                          ) : null}
                          <details className="ec-provider-role-details">
                            <summary>Role</summary>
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
                </div>
              </details>

              <div className="ec-composer-actions">
                <button
                  type="button"
                  className="ec-btn ec-btn-primary ec-composer-send"
                  onClick={onSendToAgents}
                  disabled={loading}
                >
                  Ask agents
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
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
