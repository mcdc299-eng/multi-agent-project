import { useCallback, useEffect, useState, useRef, type CSSProperties } from "react";
import { fittedPanelWidths, readViewPreferences, saveViewPreferences } from "./viewPreferences";
import { conversationKey, conversationRoots, retainExistingSelections, liveMessageEvents, completedTimeline, downloadConversationMarkdown } from "./chatOperations";
import { PanelResizeHandle } from "./components/PanelResizeHandle";

import {
  discoverLocalModels, getLocalModels, saveLocalSettings, testLocalModel, getRunActivity, deleteConversation, exportConversationMarkdown,
  compressPersistedRun,
  createRun,
  exportRunJson,
  exportRunMarkdown,
  orchestrateRun, getDeliberation, cancelRoom, getOpsMonitor,
  fetchProviderPolicy,
  fetchProviderReadiness,
  followUpRun,
  generatePersistedImplementationTask,
  getApiBaseUrl,
  getAuthStatus,
  getConversationThread,
  listArtifacts,
  listProviderRuns,
  listProviders,
  listRuns,
  login,
  logout,
  postProviderSmokeTest,
  reframeRun,
  synthesizeRun,
} from "./api";
import { CompressionPanel } from "./components/CompressionPanel";
import { eligibleTurnParticipants } from "./roomParticipants";
import { MarkdownResponse } from "./components/MarkdownResponse";
import { CopyButton } from "./components/CopyButton";
import { ImplementationHandoffPanel } from "./components/ImplementationHandoffPanel";
import { RawAskInput } from "./components/RawAskInput";
import { ReframedPromptPanel } from "./components/ReframedPromptPanel";
import { RunReviewPanel } from "./components/RunReviewPanel";
import { SensitivitySelector } from "./components/SensitivitySelector";
import type {
  AgentActivityEvent, LocalBackend, LocalModelsState, LocalModelTestResult,
  ArtifactRecord,
  AuthStatusResponse,
  ChatMode, DeliberationAction, DeliberationState, OrchestrationRequest, OpsMonitor,
  CompressionResponse,
  ConversationTurnBundle,
  ImplementationTarget,
  ImplementationTaskResponse,
  ProviderCapability,
  ProviderPolicyResponse,
  ProviderRole,
  ProviderRunRecord,
  ProviderSmokeTestResult,
  ProvidersReadinessResponse,
  ReframeResponse,
  RunRecord,
  RunType,
  Sensitivity,
  SynthesisResponse,
} from "./types";

const DEFAULT_FANOUT_ROLES: Record<string, ProviderRole> = {
  mock_chatgpt: "researcher",
  mock_claude: "critic",
  mock_gemini: "synthesizer",
  mock_generalist: "researcher",
  mock_critic: "critic",
  mock_recommender: "synthesizer",
  mock_architect: "architect",
  mock_dev_critic: "critic",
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

/** Sent to API as ProviderRole; labels avoid role-style agent names in the UI. */
const PROVIDER_ROLE_LABELS: Record<ProviderRole, string> = {
  architect: "Architecture routing",
  critic: "Review & pushback routing",
  implementer: "Implementation routing",
  researcher: "Exploration routing",
  synthesizer: "Synthesis routing",
  alternative_perspective: "Alternative angle routing",
};

/** Old fanout rows may still reference these ids; /providers may not list them. */
const LEGACY_PROVIDER_DISPLAY: Record<string, string> = {
  mock_generalist: "Mock ChatGPT",
  mock_critic: "Mock Claude",
  mock_recommender: "Mock Gemini",
};

const ROOM_BEHAVIORS: { value: ChatMode; roomLabel: string; hint: string }[] = [
  { value: "independent", roomLabel: "Independent", hint: "Each model answers independently. Discuss or synthesize afterward if useful." },
  { value: "discussion", roomLabel: "Discussion", hint: "Independent replies, then up to 10 additional discussion messages as peer answers arrive. Discuss again adds another 10 slots." },
  { value: "consensus", roomLabel: "Consensus", hint: "Independent replies, up to 10 additional discussion messages, then a selected model synthesizes the results. Agreement is not guaranteed." },
];
const DEFAULT_ROOM_PROVIDER_IDS = ["mock_chatgpt", "mock_claude", "mock_gemini"] as const;

const REAL_EXTERNAL_PROVIDER_IDS = ["openai_responses", "anthropic_messages"] as const;

const AGENT_PRESETS: { key: string; label: string; providerIds: string[] }[] = [
  {
    key: "balanced",
    label: "Default room (ChatGPT · Claude · Gemini mocks)",
    providerIds: [...DEFAULT_ROOM_PROVIDER_IDS],
  },
  {
    key: "debate_trio",
    label: "Balanced three-model room",
    providerIds: [...DEFAULT_ROOM_PROVIDER_IDS],
  },
  {
    key: "careful_review",
    label: "Careful review (Claude + ChatGPT mocks)",
    providerIds: ["mock_claude", "mock_chatgpt"],
  },
  {
    key: "broad_comparison",
    label: "Broad comparison (ChatGPT + Gemini mocks)",
    providerIds: ["mock_chatgpt", "mock_gemini"],
  },
  {
    key: "implementation_scaffold",
    label: "Implementation (scaffold)",
    providerIds: ["mock_architect", "mock_dev_critic", "mock_implementer"],
  },
  {
    key: "dev_stress",
    label: "Dev mocks + fault injection",
    providerIds: ["mock_architect", "mock_dev_critic", "mock_implementer", "mock_faulty"],
  },
];

const EXAMPLE_CHIPS: { label: string; text: string }[] = [
  { label: "Compare two approaches", text: "Compare two concrete approaches to this problem and call out trade-offs." },
  { label: "Debate a decision", text: "What are the strongest arguments for and against this decision?" },
  { label: "Find gaps in my plan", text: "What am I missing or underestimating in this plan?" },
  { label: "Solve a design problem", text: "Help me refine this design given these constraints." },
];

function mapChatModeToRunType(mode: ChatMode): RunType {
  return mode === "independent" ? "research" : mode === "discussion" ? "critique" : "decision";
}
function metricsText(row: { latency_ms?: number | null; input_tokens?: number | null; output_tokens?: number | null; estimated_cost_usd?: number | null }) {
  return [
    row.latency_ms != null ? `${row.latency_ms} ms` : "Time unknown",
    `Tokens in: ${row.input_tokens ?? "unknown"} · out: ${row.output_tokens ?? "unknown"}`,
    row.estimated_cost_usd != null ? `Estimated provider fee: $${row.estimated_cost_usd.toLocaleString(undefined, { maximumFractionDigits: 8 })}` : "Provider fee unknown",
  ].join(" · ");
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
    return "New chat";
  }
  return t.length > max ? `${t.slice(0, max)}…` : t;
}

function apiBaseShort(): string {
  const u = getApiBaseUrl();
  try {
    const url = new URL(u);
    return `${url.hostname}:${url.port || (url.protocol === "https:" ? "443" : "80")}`;
  } catch {
    return u.length > 24 ? `${u.slice(0, 22)}…` : u;
  }
}

function agentFriendlyError(displayName: string, err: string): string {
  const e = err.toLowerCase();
  if (e.includes("external_provider_blocked")) {
    return `${displayName} did not run: confirm external models in Agent room.`;
  }
  if (e.includes("provider_disabled")) {
    return `${displayName} is not available in this environment.`;
  }
  if (e.includes("request_timeout")) return `${displayName} exceeded the configured timeout.`;
  if (e.includes("request_cancelled")) return `${displayName} was cancelled.`;
  if (e.includes("insufficient memory")) return `${displayName}: runtime reported insufficient memory. Try a smaller model or lower concurrency.`;
  if (e.includes("local runtime")) return `${displayName}: ${err.replace(/^provider_error:\s*/, "")}`;
  return `${displayName} could not finish a reply.`;
}

export default function App() {
  const [chatMode, setChatMode] = useState<ChatMode>("independent");
  const [synthesizerId, setSynthesizerId] = useState("");
  const [turnSynthesizerId, setTurnSynthesizerId] = useState("");
  const [concurrency, setConcurrency] = useState(8);
  const [timeoutSeconds, setTimeoutSeconds] = useState(180);
  const [selectedChatIds, setSelectedChatIds] = useState<string[]>([]);
  const [chatBulkStatus, setChatBulkStatus] = useState<string | null>(null);
  const [chatBulkError, setChatBulkError] = useState<string | null>(null);
  const [deliberations, setDeliberations] = useState<Record<string, DeliberationState>>({});
  const [pendingAction, setPendingAction] = useState<{runId: string; request: OrchestrationRequest} | null>(null);
  const [roomRunning, setRoomRunning] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [monitor, setMonitor] = useState<OpsMonitor | null>(null);
  const [monitorError, setMonitorError] = useState(false);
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
  const [selectedProviderIds, setSelectedProviderIds] = useState<string[]>([]);
  const [agentPresetKey, setAgentPresetKey] = useState<string>("custom");
  const [providerRoles, setProviderRoles] = useState<Record<string, ProviderRole>>({});
  const [providerRuns, setProviderRuns] = useState<ProviderRunRecord[]>([]);
  const [conversationThread, setConversationThread] = useState<ConversationTurnBundle[] | null>(null);
  const [synthesis, setSynthesis] = useState<SynthesisResponse | null>(null);
  const [savedJointMarkdown, setSavedJointMarkdown] = useState<string | null>(null);
  const [providerPolicy, setProviderPolicy] = useState<ProviderPolicyResponse | null>(null);
  const [externalProviderConfirm, setExternalProviderConfirm] = useState(false);
  const [pendingAgentSend, setPendingAgentSend] = useState(false);
  const [agentRoomOpen, setAgentRoomOpen] = useState(false);
  const [viewPreferences, setViewPreferences] = useState(readViewPreferences);
  const toggleTheme = () => setViewPreferences(prev => ({...prev, theme: prev.theme === "dark" ? "light" : "dark"}));
  useEffect(() => {
    document.documentElement.dataset.theme = viewPreferences.theme;
    saveViewPreferences(viewPreferences);
  }, [viewPreferences]);
  const [navOpen, setNavOpen] = useState(() => window.innerWidth >= 920);
  const [activityOpen, setActivityOpen] = useState(() => window.innerWidth >= 1120);
  const [viewportWidth, setViewportWidth] = useState(() => window.innerWidth);
  useEffect(() => {
    const resize = () => setViewportWidth(window.innerWidth);
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, []);
  const fittedWidths = fittedPanelWidths(viewPreferences, viewportWidth, navOpen, activityOpen);
  const setPanelWidth = (key: "chatsWidth" | "activityWidth" | "settingsWidth", width: number) => {
    setViewPreferences(prev => {
      // When both desktop panels are constrained, preserve the other panel's
      // currently visible width while following the cursor.
      if (viewportWidth >= 1120 && navOpen && activityOpen && key !== "settingsWidth") {
        const other = key === "chatsWidth" ? "activityWidth" : "chatsWidth";
        return {...prev, [other]: fittedWidths[other], [key]: width};
      }
      return prev[key] === width ? prev : {...prev, [key]: width};
    });
  };
  const [activity, setActivity] = useState<AgentActivityEvent[]>([]);
  const [activityError, setActivityError] = useState(false);
  const [localState, setLocalState] = useState<LocalModelsState | null>(null);
  const [localBackend, setLocalBackend] = useState<LocalBackend>("ollama");
  const [localUrl, setLocalUrl] = useState("http://127.0.0.1:11434");
  const [localBusy, setLocalBusy] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const [localTest, setLocalTest] = useState<LocalModelTestResult | null>(null);
  const [localTestId, setLocalTestId] = useState("");
  const explicitSelection = useRef(false);
  const [providerReadiness, setProviderReadiness] = useState<ProvidersReadinessResponse | null>(null);
  const [providerReadinessLoading, setProviderReadinessLoading] = useState(false);
  const [realSmokeConfirm, setRealSmokeConfirm] = useState(false);
  const [realSmokeSelected, setRealSmokeSelected] = useState<string[]>([]);
  const [realSmokeResults, setRealSmokeResults] = useState<ProviderSmokeTestResult[] | null>(null);
  const [realSmokeLoading, setRealSmokeLoading] = useState(false);
  const [authStatus, setAuthStatus] = useState<AuthStatusResponse | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [loginUsername, setLoginUsername] = useState("");
  const [loginPassword, setLoginPassword] = useState("");

  const refreshRuns = async () => {
    const runList = await listRuns();
    setRuns(runList);
    setSelectedChatIds(prev => retainExistingSelections(prev, runList));
  };

  const loadProviderReadiness = useCallback(async () => {
    setProviderReadinessLoading(true);
    try {
      const data = await fetchProviderReadiness();
      setProviderReadiness(data);
    } catch {
      setProviderReadiness(null);
    } finally {
      setProviderReadinessLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!agentRoomOpen) {
      return;
    }
    void loadProviderReadiness();
  }, [agentRoomOpen, loadProviderReadiness]);

  const toggleRealSmokeProvider = (id: string) => {
    setRealSmokeSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const onRealSmokeTest = async () => {
    if (!realSmokeConfirm || realSmokeSelected.length === 0) {
      return;
    }
    setRealSmokeLoading(true);
    setRealSmokeResults(null);
    setError(null);
    try {
      const res = await postProviderSmokeTest({
        selected_providers: realSmokeSelected,
        external_provider_confirmation: true,
      });
      setRealSmokeResults(res.results);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Smoke test failed");
    } finally {
      setRealSmokeLoading(false);
    }
  };

  const providerDisplayName = (id: string) =>
    providers.find((p) => p.provider_id === id)?.display_name ?? LEGACY_PROVIDER_DISPLAY[id] ?? id;

  const onNewChat = () => {
    setExternalProviderConfirm(false);
    setCurrentRunId(null);
    setPendingAction(null);
    setTurnSynthesizerId("");
    setDeliberations({});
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
    // Keep room configuration across new conversations.
    setActivity([]);
    setConversationThread(null);
  };

  const applyAgentPreset = (key: string) => {
    explicitSelection.current = true;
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
    setLoading(true);
    setExternalProviderConfirm(false);
    setPendingAgentSend(false);
    setAgentPresetKey("custom");
    setPendingAction(null);
    setTurnSynthesizerId("");
    setDeliberations({});
    setReframe(null);
    setProviderPolicy(null);
    setExportMarkdownText("");
    setExportJsonText("");
    setCompression(null);
    setImplementationTask(null);
    setSynthesis(null);
    setSavedJointMarkdown(null);
    setError(null);
    try {
      const thread = await getConversationThread(run.id);
      const turns = thread.turns;
      const latest = turns[turns.length - 1];
      setConversationThread(turns);
      setCurrentRunId(latest.run.id);

      setSensitivity(latest.run.sensitivity);
      setEditablePrompt(latest.run.reframed_prompt ?? "");
      setProviderRuns(latest.provider_runs);
      const artifactList = await listArtifacts(latest.run.id);
      setArtifacts(artifactList);
      const synArt = artifactList.find((a) => a.artifact_type === "synthesis_summary");
      setSavedJointMarkdown(synArt?.content_markdown ?? null);
    } catch {
      setConversationThread(null);
      setCurrentRunId(run.id);

      setSensitivity(run.sensitivity);
      setEditablePrompt(run.reframed_prompt ?? "");
      try {
        const [artifactList, pr] = await Promise.all([listArtifacts(run.id), listProviderRuns(run.id)]);
        setArtifacts(artifactList);
        setProviderRuns(pr);
        const synArt = artifactList.find((a) => a.artifact_type === "synthesis_summary");
        setSavedJointMarkdown(synArt?.content_markdown ?? null);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load this chat");
      }
    } finally { setLoading(false); }
  };

  const toggleProvider = (id: string) => {
    const cap = providers.find((p) => p.provider_id === id);
    if (cap && !cap.enabled) {
      return;
    }
    explicitSelection.current = true;
    setAgentPresetKey("custom");
    setSelectedProviderIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
    setProviderRoles((prev) => ({
      ...prev,
      [id]: prev[id] ?? DEFAULT_FANOUT_ROLES[id] ?? "researcher",
    }));
  };

  const makeRequest = (action: DeliberationAction): OrchestrationRequest => {
    const ids = action === "start"
      ? selectedProviderIds
      : eligibleTurnParticipants(providerRuns, providers).map(r => r.provider_id);
    const chosenSynth = action === "start" ? synthesizerId : turnSynthesizerId || synthesizerId;
    const synth = ids.includes(chosenSynth) ? chosenSynth : ids[0] ?? null;
    return {
      action, mode: chatMode, selected_providers: ids,
      provider_roles: Object.fromEntries(ids.map(id => [id, providerRoles[id] ?? providerRuns.find(r => r.provider_id === id)?.provider_role ?? DEFAULT_FANOUT_ROLES[id] ?? "researcher"])),
      synthesizer_provider_id: synth, concurrency, timeout_seconds: Math.max(10, Math.min(300, Math.round(timeoutSeconds || 10))),
      external_provider_confirmation: false,
    };
  };

  const executeAction = async (runId: string, request: OrchestrationRequest, confirmed = false) => {
    const ids = [...new Set([...request.selected_providers, ...(request.synthesizer_provider_id ? [request.synthesizer_provider_id] : [])])];
    const pol = await fetchProviderPolicy(runId, ids);
    setProviderPolicy(pol);
    const needsConsent = pol.requires_any_confirmation || ids.some(id => providers.find(p => p.provider_id === id)?.requires_external_network);
    if (needsConsent && !confirmed) {
      setPendingAction({runId, request});
      setPendingAgentSend(true);
      setExternalProviderConfirm(false);
      setError("Review external provider consent in Settings, then tap Continue.");
      setAgentRoomOpen(true);
      return false;
    }
    setExternalProviderConfirm(false);
    setPendingAction(null);
    setPendingAgentSend(false);
    setRoomRunning(true);
    try {
      const data = await orchestrateRun(runId, {...request, external_provider_confirmation: confirmed});
      setDeliberations(prev => ({...prev, [runId]: data}));
    } finally {
      setRoomRunning(false);
      // Refresh even after cancellation or a partial failure.
      const [pr, thread, art, deliberation] = await Promise.allSettled([listProviderRuns(runId), getConversationThread(runId), listArtifacts(runId), getDeliberation(runId)]);
      if (pr.status === "fulfilled") setProviderRuns(pr.value);
      if (thread.status === "fulfilled") setConversationThread(thread.value.turns);
      if (art.status === "fulfilled") setArtifacts(art.value);
      if (deliberation.status === "fulfilled") setDeliberations(prev => ({...prev, [runId]: deliberation.value}));
    }
    return true;
  };

  const onContinueToAgents = async () => {
    if (!pendingAction || !externalProviderConfirm) return;
    setLoading(true); setError(null);
    try {
      const ok = await executeAction(pendingAction.runId, pendingAction.request, true);
      if (ok && pendingAction.request.action === "start") setRawAsk("");
      await refreshRuns();
    } catch (err) { setError(err instanceof Error ? err.message : "Could not continue"); }
    finally { setLoading(false); }
  };

  const onRoomAction = async (action: "discuss" | "synthesize") => {
    if (!currentRunId) return;
    setLoading(true); setError(null);
    try { await executeAction(currentRunId, makeRequest(action)); await refreshRuns(); }
    catch (err) { setError(err instanceof Error ? err.message : "Room action failed"); }
    finally { setLoading(false); }
  };

  const onStopRoom = async () => {
    if (!currentRunId || stopping) return;
    setStopping(true);
    try {
      const result = await cancelRoom(currentRunId);
      if (!result.cancelled) setError("No active room was found to stop. Check activity and try again if needed.");
    } catch (err) { setError(err instanceof Error ? err.message : "Could not stop room"); }
    finally { setStopping(false); }
  };

  const refreshMonitor = async () => {
    try { setMonitor(await getOpsMonitor()); setMonitorError(false); }
    catch { setMonitorError(true); }
  };

  const onSendToAgents = async () => {
    const message = rawAsk.trim();
    if (!message) {
      setError("Enter a message.");
      return;
    }
    if (chatMode !== "independent" && selectedProviderIds.length < 2) {
      setError("Discussion and consensus require at least two selected models.");
      return;
    }
    if (selectedProviderIds.length === 0) {
      setError("Choose models in Settings or start the mock demo.");
      setAgentRoomOpen(true);
      return;
    }
    setLoading(true);
    setError(null);
    setExternalProviderConfirm(false);
    setPendingAgentSend(false);
    setPendingAction(null);
    setSynthesis(null);
    setSavedJointMarkdown(null);
    try {
      let run: RunRecord;
      if (currentRunId) {
        let parentId = currentRunId;
        try {
          const thread = await getConversationThread(currentRunId);
          parentId = thread.turns[thread.turns.length - 1].run.id;
        } catch {
          parentId = currentRunId;
        }
        run = await followUpRun(parentId, {
          message,
          run_type: mapChatModeToRunType(chatMode),
          sensitivity,
        });
      } else {
        run = await createRun({
          raw_ask: message,
          run_type: mapChatModeToRunType(chatMode),
          sensitivity,
        });
      }
      setCurrentRunId(run.id);
      setTurnSynthesizerId(synthesizerId);
      setProviderRuns([]);
      setImplementationTask(null);
      setCompression(null);
      setExportMarkdownText("");
      setExportJsonText("");
      setArtifacts([]);
      /* Keep the main column visible: run may not be in `runs` until refresh; thread fetch can fail briefly. */
      setConversationThread([{ run, provider_runs: [] }]);
      try {
        const threadFresh = await getConversationThread(run.id);
        setConversationThread(threadFresh.turns);
      } catch {
        /* keep optimistic single-turn thread */
      }

      const reframed = await reframeRun(run.id);
      setReframe(reframed);
      setEditablePrompt(reframed.reframed_prompt);

      const ok = await executeAction(run.id, makeRequest("start"));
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
      try {
        const t = await getConversationThread(currentRunId);
        setConversationThread(t.turns);
      } catch {
        /* ignore */
      }
      await refreshRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create legacy extractive summary");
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

  const applyLocalState = (data: LocalModelsState, initialize = false) => {
    setLocalState(data);
    setLocalBackend(data.backend);
    setLocalUrl(data.base_url);
    setLocalTestId((prev) => data.models.some(m => m.provider_id === prev) ? prev : data.models[0]?.provider_id ?? "");
    if (initialize && !explicitSelection.current && data.connected && data.models.length) {
      setSelectedProviderIds(data.models.slice(0, 3).map(m => m.provider_id));
      setAgentPresetKey("custom");
    }
  };

  const refreshLocal = async (save = false) => {
    setLocalBusy(true);
    setLocalError(null);
    setLocalTest(null);
    try {
      if (save) await saveLocalSettings({backend: localBackend, base_url: localUrl});
      const data = await discoverLocalModels();
      applyLocalState(data, !explicitSelection.current);
      const caps = await listProviders();
      setProviders(caps);
      // Remove providers that are no longer registered, never replace a user's explicit selection.
      setSelectedProviderIds(prev => prev.filter(id => caps.some(c => c.provider_id === id)));
      setLocalError(data.error);
    } catch (e) {
      setLocalError(e instanceof Error ? e.message : "Local discovery failed.");
    } finally { setLocalBusy(false); }
  };

  const runLocalTest = async () => {
    if (!localTestId) return;
    setLocalBusy(true);
    setLocalError(null);
    setLocalTest(null);
    try { setLocalTest(await testLocalModel(localTestId)); }
    catch (e) { setLocalError(e instanceof Error ? e.message : "Connection test failed."); }
    finally { setLocalBusy(false); }
  };

  useEffect(() => {
    if (!authStatus) return;
    if (authStatus.auth_enabled && !authStatus.authenticated) {
      setProviders([]); setLocalState(null); return;
    }
    let cancelled = false;
    void (async () => {
      setLocalBusy(true);
      try {
        const settings = await getLocalModels();
        if (cancelled) return;
        applyLocalState(settings);
        const data = await discoverLocalModels();
        if (cancelled) return;
        applyLocalState(data, true);
        setLocalError(data.error);
      } catch (err) {
        if (!cancelled) setLocalError(err instanceof Error ? err.message : "Local discovery unavailable.");
      } finally {
        if (!cancelled) {
          setLocalBusy(false);
          try {
            const caps = await listProviders();
            if (cancelled) return;
            setProviders(caps);
            setSelectedProviderIds(prev => prev.filter(id => caps.some(c => c.provider_id === id)));
            await refreshRuns();
          }
          catch (err) { setError(err instanceof Error ? err.message : "Failed to load providers"); }
        }
      }
    })();
    return () => { cancelled = true; };
  }, [authStatus]);

  const currentDeliberation = currentRunId ? deliberations[currentRunId] : undefined;
  const isRoomActive = roomRunning || Boolean(currentDeliberation?.active);
  const turnIds = (conversationThread ?? []).map(t => t.run.id).join(",");
  useEffect(() => {
    let cancelled = false;
    const ids = [...new Set([...turnIds.split(",").filter(Boolean), ...(currentRunId ? [currentRunId] : [])])];
    void Promise.all(ids.map(async id => {
      try {
        const data = await getDeliberation(id);
        if (!cancelled) setDeliberations(prev => ({...prev, [id]: data}));
      } catch { /* older records may not have deliberation data */ }
    }));
    return () => { cancelled = true; };
  }, [turnIds, currentRunId]);

  useEffect(() => {
    setActivity([]); setActivityError(false);
    if (!currentRunId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function poll() {
      try {
        const [activityData, data] = await Promise.all([getRunActivity(currentRunId!), getDeliberation(currentRunId!)]);
        if (!cancelled) {
          setActivity(activityData.events); setActivityError(false);
          {
            const pr = await listProviderRuns(currentRunId!);
            if (!cancelled) {
              setProviderRuns(pr);
              setConversationThread(prev => prev?.map(t => t.run.id === currentRunId ? {...t, provider_runs: pr} : t) ?? null);
              setDeliberations(prev => ({...prev, [currentRunId!]: data}));
            }
          }
        }
      } catch { if (!cancelled) setActivityError(true); }
      finally { if (!cancelled && isRoomActive) timer = setTimeout(poll, 700); }
    }
    void poll();
    return () => { cancelled = true; if (timer) clearTimeout(timer); };
  }, [currentRunId, isRoomActive]);

  useEffect(() => { if (agentRoomOpen) void refreshMonitor(); }, [agentRoomOpen, isRoomActive]);
  useEffect(() => {
    if (!selectedProviderIds.includes(synthesizerId)) setSynthesizerId(selectedProviderIds[0] ?? "");
  }, [selectedProviderIds, synthesizerId]);

  useEffect(() => {
    setExternalProviderConfirm(false);
  }, [selectedProviderIds, currentRunId]);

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
      setSelectedChatIds([]);
      setChatBulkStatus(null);
      setChatBulkError(null);
      setRuns([]);
      setPendingAgentSend(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Logout failed");
    } finally {
      setLoading(false);
    }
  };

  const currentRun = currentRunId ? runs.find((r) => r.id === currentRunId) : undefined;
  const activeConversationId =
    conversationThread?.[0]?.run.conversation_id ??
    currentRun?.conversation_id ??
    currentRunId ??
    undefined;
  const sidebarRunIsActive = (run: RunRecord) =>
    run.id === currentRunId ||
    (!!activeConversationId &&
      (run.conversation_id === activeConversationId || run.id === activeConversationId));

  const chatRoots = conversationRoots(runs);
  const allChatsSelected = chatRoots.length > 0 && chatRoots.every(run => selectedChatIds.includes(conversationKey(run)));
  const toggleChatSelection = (id: string) => setSelectedChatIds(prev => prev.includes(id) ? prev.filter(value => value !== id) : [...prev, id]);
  const onDeleteSelectedChats = async () => {
    if (loading || isRoomActive || !selectedChatIds.length) return;
    const ids = [...selectedChatIds];
    if (!window.confirm(`Permanently delete ${ids.length} selected chat${ids.length === 1 ? "" : "s"}, including every message and result? This cannot be undone.`)) return;
    setLoading(true); setChatBulkStatus(null); setChatBulkError(null);
    const deleted: string[] = [];
    const failures: string[] = [];
    for (const id of ids) {
      try {
        const result = await deleteConversation(id);
        if (!result.deleted) throw new Error("Deletion was not confirmed.");
        deleted.push(id);
      } catch (err) {
        const name = chatRoots.find(r => conversationKey(r) === id);
        failures.push(`${name ? runPreview(name) : id}: ${err instanceof Error ? err.message : "Deletion failed"}`);
      }
    }
    if (activeConversationId && deleted.includes(activeConversationId)) onNewChat();
    // Remove only confirmed deletions, even if refreshing the list fails.
    setRuns(prev => prev.filter(run => !deleted.includes(conversationKey(run))));
    setSelectedChatIds(prev => prev.filter(id => !deleted.includes(id)));
    try { await refreshRuns(); } catch { failures.push("Could not refresh the chat list. Confirmed deletions are still removed locally."); }
    setChatBulkStatus(deleted.length ? `Deleted ${deleted.length} chat${deleted.length === 1 ? "" : "s"}.` : null);
    if (failures.length) setChatBulkError(failures.join("\n"));
    setLoading(false);
  };

  const onExportSelectedChats = async () => {
    if (loading || isRoomActive || !selectedChatIds.length) return;
    const ids = [...selectedChatIds];
    setLoading(true); setChatBulkStatus(null); setChatBulkError(null);
    const exported: string[] = [];
    const failures: string[] = [];
    try {
      for (const id of ids) {
        try { exported.push(await exportConversationMarkdown(id)); }
        catch (err) {
          const name = chatRoots.find(r => conversationKey(r) === id);
          failures.push(`${name ? runPreview(name) : id}: ${err instanceof Error ? err.message : "Export failed"}`);
        }
      }
      if (exported.length) {
        downloadConversationMarkdown(exported);
        setChatBulkStatus(`Downloaded ${exported.length} chat${exported.length === 1 ? "" : "s"} as Markdown.`);
      }
    } catch (err) { failures.push(err instanceof Error ? err.message : "Could not prepare download"); }
    finally {
      if (failures.length) setChatBulkError(failures.join("\n"));
      setLoading(false);
    }
  };

  const displayTurns: ConversationTurnBundle[] =
    conversationThread && conversationThread.length > 0
      ? conversationThread
      : currentRunId && currentRun
        ? [{ run: currentRun, provider_runs: providerRuns }]
        : [];

  const turnParticipants = displayTurns.find(bundle => bundle.run.id === currentRunId)?.provider_runs ?? providerRuns;
  const currentParticipants = eligibleTurnParticipants(turnParticipants, providers);
  const excludedParticipants = isRoomActive ? [] : [...new Map(turnParticipants.filter(r => !currentParticipants.some(p => p.provider_id === r.provider_id)).map(r => [r.provider_id, r])).values()];
  const successfulParticipants = currentParticipants.length;
  const selectedAgentCount = selectedProviderIds.length;
  const behaviorLabel = ROOM_BEHAVIORS.find((r) => r.value === chatMode)?.roomLabel ?? "";
  const roomSummary = `${selectedProviderIds.length ? selectedProviderIds.map(providerDisplayName).join(", ") : "No models selected"} · ${behaviorLabel} · ${sensitivity}`;

  const agentRoomPanel = (
    <div className="ec-agent-room-inner">
      <div className="ec-agent-room-header">
        <h2 id="agent-room-title" className="ec-agent-room-title">
          Settings
        </h2>
        <div className="ec-panel-header-actions">
        <button
          type="button"
          className="ec-btn ec-btn-ghost ec-agent-room-close"
          onClick={() => setAgentRoomOpen(false)}
          aria-label="Close Agent room"
        >
          Close
        </button></div>
      </div>
      <p className="ec-agent-room-intro">
        Choose local models and configure this chat. Hosted providers are optional and follow the privacy settings.
      </p>

      <section className="ec-local-setup">
        <div className="ec-settings-title"><h3>Local models</h3><span className={localState?.connected ? "ec-online" : "ec-muted"}>{localBusy ? "Checking…" : localState?.connected ? "Connected" : "Not connected"}</span></div>
        <p className="ec-help">Use a trusted local-only runtime on the backend computer; never point it at a cloud proxy. No hosted connection is required. Only chat-capable models are offered here; embedding-only models are not conversation participants.</p>
        <label className="ec-input-wrap"><span className="ec-label">Runtime</span>
          <select className="ec-select" value={localBackend} disabled={localBusy || loading} onChange={e => { const value = e.target.value as LocalBackend; setLocalBackend(value); setLocalUrl(value === "ollama" ? "http://127.0.0.1:11434" : "http://127.0.0.1:1234"); }}>
            <option value="ollama">Ollama</option><option value="openai-compatible">OpenAI-compatible local server</option>
          </select>
        </label>
        <label className="ec-input-wrap"><span className="ec-label">Local endpoint</span><input className="ec-input" value={localUrl} onChange={e => setLocalUrl(e.target.value)} disabled={localBusy || loading}/></label>
        <div className="ec-actions"><button className="ec-btn ec-btn-primary" type="button" onClick={() => void refreshLocal(true)} disabled={localBusy || loading}>Save &amp; discover</button><button className="ec-btn ec-btn-secondary" type="button" onClick={() => void refreshLocal()} disabled={localBusy || loading}>Refresh models</button></div>
        <p className="ec-help">Refresh models checks the saved local runtime for newly installed or removed chat models. Save &amp; discover applies endpoint changes first. Neither runs an inference task.</p>
        {localError ? <p className="ec-help" role="status">{localError}</p> : null}
        {localState?.models.length ? <><label className="ec-input-wrap"><span className="ec-label">Test a discovered model</span><select className="ec-select" value={localTestId} disabled={localBusy || loading} onChange={e => setLocalTestId(e.target.value)}>{localState.models.map(m => <option key={m.provider_id} value={m.provider_id}>{m.display_name}</option>)}</select></label><button type="button" className="ec-btn ec-btn-secondary" onClick={() => void runLocalTest()} disabled={localBusy || !localTestId || loading}>Test connection</button></> : <p className="ec-help">No chat-capable models discovered yet. Install or start a generative model in your runtime, then refresh.</p>}
        {localTest ? <p className="ec-help" role="status">{localTest.status === "success" ? "Test succeeded" : "Test failed"}{localTest.latency_ms != null ? ` · ${localTest.latency_ms} ms` : ""}{localTest.error ? `: ${localTest.error}` : ""}</p> : null}
        <button className="ec-btn ec-btn-ghost" type="button" onClick={() => applyAgentPreset("balanced")} disabled={loading || localBusy}>Use mock demo instead</button>
      </section>
      <label className="ec-input-wrap">
        <span className="ec-label">Room behavior</span>
        <select
          className="ec-select"
          value={chatMode}
          onChange={(e) => setChatMode(e.target.value as ChatMode)}
          disabled={loading || isRoomActive}
        >
          {ROOM_BEHAVIORS.map((m) => (
            <option key={m.value} value={m.value}>
              {m.roomLabel}
            </option>
          ))}
        </select>
      </label>
      <p className="ec-help">{ROOM_BEHAVIORS.find((m) => m.value === chatMode)?.hint}</p>

      <label className="ec-input-wrap">
        <span className="ec-label">Synthesizing model</span>
        <select className="ec-select" value={synthesizerId} disabled={loading || isRoomActive || pendingAgentSend} onChange={e => setSynthesizerId(e.target.value)}>
          {!selectedProviderIds.length && <option value="">Select models first</option>}
          {selectedProviderIds.map(id => <option key={id} value={id}>{providerDisplayName(id)}</option>)}
        </select>
      </label>
      <div className="ec-room-limits">
        <label className="ec-input-wrap"><span className="ec-label">Concurrent calls</span><select className="ec-select" value={concurrency} disabled={loading || isRoomActive || pendingAgentSend} onChange={e=>setConcurrency(Number(e.target.value))}>{[8,1,2,3,4,5,6,7].map(v=><option key={v} value={v}>{v === 8 ? "All selected (up to 8)" : v}</option>)}</select></label>
        <label className="ec-input-wrap"><span className="ec-label">Timeout per call (s)</span><input className="ec-select" type="number" min={10} max={300} value={timeoutSeconds || ""} disabled={loading || isRoomActive || pendingAgentSend} onChange={e=>setTimeoutSeconds(Number(e.target.value))} onBlur={()=>setTimeoutSeconds(v=>Math.max(10,Math.min(300,Math.round(v || 10))))}/></label>
        <div className="ec-input-wrap"><span className="ec-label">Discussion limit</span><span className="ec-help">10 additional message slots per trigger</span></div>
      </div>
      <p className="ec-help">Discussion and synthesis on a completed turn use successful replies from that turn's available original participants. Choose its synthesis model in the Room & activity sidebar. By default all selected models receive requests together. The local runtime may still queue inference or run out of memory; lower this setting if needed.</p>
      <label className="ec-input-wrap">
        <span className="ec-label">Room preset</span>
        <select
          className="ec-select"
          value={agentPresetKey}
          onChange={(e) => applyAgentPreset(e.target.value)}
          disabled={loading || isRoomActive}
        >
          {AGENT_PRESETS.map((p) => (
            <option key={p.key} value={p.key}>
              {p.label}
            </option>
          ))}
          <option value="custom">Custom ({selectedAgentCount} models)</option>
        </select>
      </label>

      <SensitivitySelector
        value={sensitivity}
        onChange={(nextSensitivity) => {
          setSensitivity(nextSensitivity);
          setExternalProviderConfirm(false);
        }}
      />

      {pendingAction && providerPolicy ? (
        <div className="ec-external-warn">
          <strong>External models need confirmation · {pendingAction.request.action}</strong>
          <p>
            This request is classified as <code>{providerPolicy.sensitivity}</code>. Confirm before the pending action sends the current message, included context, and (when applicable) model answers or peer reviews to the listed external AI providers.
          </p>
          <ul>
            {providerPolicy.decisions
              .filter((d) => d.requires_confirmation || providers.find(p => p.provider_id === d.provider_id)?.requires_external_network)
              .map((d) => (
                <li key={d.provider_id}>
                  <code>{d.provider_id}</code> — {d.reason}
                </li>
              ))}
          </ul>
          <label className="ec-confirm-check">
            <input
              type="checkbox"
              checked={externalProviderConfirm}
              onChange={(e) => setExternalProviderConfirm(e.target.checked)}
              disabled={loading || isRoomActive}
            />
            <span>I authorize this pending action to send its required context to the listed external AI providers.</span>
          </label>
        </div>
      ) : null}

      <div className="ec-label" style={{ marginTop: 12 }}>
        Models in this room
      </div>
      <div className="ec-provider-list-room">
        {[...providers].sort((a,b) => Number(b.provider_type === "local_private") - Number(a.provider_type === "local_private")).map((p) => {
          const selected = selectedProviderIds.includes(p.provider_id);
          return (
            <div
              key={p.provider_id}
              className={`ec-provider-row ${p.enabled ? "" : "is-disabled"} ${selected ? "is-selected" : ""}`}
            >
              <label className="ec-provider-row-label">
                <input
                  type="checkbox"
                  disabled={!p.enabled || loading || localBusy}
                  checked={selected}
                  onChange={() => toggleProvider(p.provider_id)}
                />
                <span className="ec-provider-row-name">{p.display_name}</span><span className="ec-provider-type">{p.provider_type === "mock" ? "Demo" : p.requires_external_network ? "Hosted" : "Local"}</span>
              </label>
              {!p.enabled && p.disabled_reason ? (
                <p className="ec-provider-row-note">{p.disabled_reason}</p>
              ) : null}
              <details className="ec-provider-row-details">
                <summary>Customize</summary>
                <span className="ec-provider-row-meta">
                  <code>{p.provider_id}</code>
                  {p.requires_external_network ? " · External" : " · Local/mock"}
                </span>
                <label className="ec-input-wrap" style={{ marginTop: 8 }}>
                  <span className="ec-label">Internal routing role</span>
                  <select
                    className="ec-select"
                    value={providerRoles[p.provider_id] ?? DEFAULT_FANOUT_ROLES[p.provider_id] ?? "researcher"}
                    onChange={(e) =>
                      setProviderRoles((prev) => ({
                        ...prev,
                        [p.provider_id]: e.target.value as ProviderRole,
                      }))
                    }
                    disabled={loading || !p.enabled || localBusy}
                  >
                    {PROVIDER_ROLES.map((role) => (
                      <option key={role} value={role}>
                        {PROVIDER_ROLE_LABELS[role]}
                      </option>
                    ))}
                  </select>
                </label>
              </details>
            </div>
          );
        })}
      </div>

      <details className="ec-real-providers-panel">
        <summary className="ec-real-providers-title">Runtime status &amp; metrics</summary>
        <button className="ec-btn ec-btn-secondary ec-btn-small" type="button" onClick={() => void refreshMonitor()}>Refresh metrics</button>
        {monitorError && <p role="status" className="ec-help">Could not load current metrics.</p>}
        {monitor && <div className="ec-ops-monitor">
          <p>Storage: {monitor.storage_ok ? "OK" : "Unavailable"} · Active rooms: {monitor.active_runs}</p>
          <p>Local runtime: {monitor.local_runtime.connected ? "Connected" : "Disconnected"} ({monitor.local_runtime.backend})</p>
          {monitor.local_runtime.error && <p className="ec-help">{monitor.local_runtime.error}</p>}
          {monitor.providers.map(row => <div key={row.provider_id} className="ec-ops-row"><strong>{providerDisplayName(row.provider_id)}</strong><p>{row.calls} calls · {row.failed} failed ({row.calls ? (100 * row.failed / row.calls).toFixed(1) : "0.0"}%) · {metricsText({...row, latency_ms: row.mean_latency_ms})}</p></div>)}
          {!monitor.providers.length && <p className="ec-help">No provider call metrics recorded.</p>}
        </div>}
      </details>
      <details className="ec-real-providers-panel">
        <summary className="ec-real-providers-title">Optional hosted providers</summary>
        <p className="ec-help">
          Live OpenAI and Anthropic calls are opt-in. This does not change your room selection.
        </p>
        {providerReadinessLoading ? <p className="ec-muted">Loading readiness…</p> : null}
        {!providerReadinessLoading && providerReadiness ? (
          <>
            <p className="ec-real-providers-summary">
              <strong>Real providers enabled</strong>: {providerReadiness.real_providers_enabled ? "Yes" : "No"}
              {" · "}
              <strong>Smoke test ready</strong>: {providerReadiness.can_run_real_smoke ? "Yes" : "No"}
            </p>
            <ul className="ec-real-providers-list">
              {providerReadiness.providers.map((p) => (
                <li key={p.provider_id}>
                  <strong>{p.display_name}</strong>
                  <div className="ec-real-providers-meta">
                    Configured: {p.configured ? "yes" : "no"} · Enabled: {p.enabled ? "yes" : "no"}
                  </div>
                  {p.disabled_reason ? <div className="ec-muted ec-real-providers-reason">{p.disabled_reason}</div> : null}
                </li>
              ))}
            </ul>
            {providerReadiness.notes.length > 0 ? (
              <ul className="ec-real-providers-notes ec-muted">
                {providerReadiness.notes.map((n, i) => (
                  <li key={i}>{n}</li>
                ))}
              </ul>
            ) : null}
            <details className="ec-real-providers-help">
              <summary>Local setup help</summary>
              <ol className="ec-help-list">
                <li>
                  In the backend <code>.env</code>, set <code>ENABLE_REAL_PROVIDERS=true</code>,{" "}
                  <code>OPENAI_API_KEY=…</code>, and <code>ANTHROPIC_API_KEY=…</code> (server-side only).
                </li>
                <li>Restart the backend.</li>
                <li>Return here and use Refresh status.</li>
              </ol>
              <p className="ec-help">Do not enter API keys in this app; they are never sent to the browser.</p>
            </details>
            <div className="ec-real-providers-smoke">
              <div className="ec-actions ec-actions-tight">
                <button
                  type="button"
                  className="ec-btn ec-btn-secondary ec-btn-small"
                  onClick={() => void loadProviderReadiness()}
                  disabled={providerReadinessLoading || loading}
                >
                  Refresh status
                </button>
              </div>
              <p className="ec-label ec-real-providers-smoke-label">Smoke test (no chat run is created)</p>
              {REAL_EXTERNAL_PROVIDER_IDS.map((pid) => {
                const entry = providerReadiness.providers.find((x) => x.provider_id === pid);
                if (!entry) {
                  return null;
                }
                return (
                  <label key={pid} className="ec-confirm-check">
                    <input
                      type="checkbox"
                      checked={realSmokeSelected.includes(pid)}
                      onChange={() => toggleRealSmokeProvider(pid)}
                      disabled={!entry.enabled || realSmokeLoading || loading}
                    />
                    <span>
                      Test {entry.display_name}
                      {!entry.enabled ? " (unavailable)" : ""}
                    </span>
                  </label>
                );
              })}
              <label className="ec-confirm-check ec-real-providers-smoke-confirm">
                <input
                  type="checkbox"
                  checked={realSmokeConfirm}
                  onChange={(e) => setRealSmokeConfirm(e.target.checked)}
                  disabled={realSmokeLoading || loading}
                />
                <span>I understand this will call the selected external AI providers.</span>
              </label>
              <div className="ec-actions">
                <button
                  type="button"
                  className="ec-btn ec-btn-secondary"
                  onClick={() => void onRealSmokeTest()}
                  disabled={
                    realSmokeLoading ||
                    loading ||
                    !realSmokeConfirm ||
                    realSmokeSelected.length === 0 ||
                    !providerReadiness.can_run_real_smoke
                  }
                >
                  Test real providers
                </button>
              </div>
              {realSmokeResults ? (
                <ul className="ec-real-providers-smoke-results">
                  {realSmokeResults.map((r) => (
                    <li key={r.provider_id}>
                      <strong>{r.display_name}</strong> — {r.status}
                      {r.latency_ms != null ? ` · ${r.latency_ms} ms` : ""}
                      {r.output ? <div className="ec-real-providers-smoke-out">{r.output.slice(0, 600)}</div> : null}
                      {r.error ? <div className="ec-real-providers-smoke-err">{r.error}</div> : null}
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          </>
        ) : null}
        {!providerReadinessLoading && !providerReadiness ? (
          <p className="ec-muted">Could not load readiness. Check the API and reopen settings.</p>
        ) : null}
      </details>
    </div>
  );

  const advancedSection = (
    <details className="ec-sidebar-advanced">
      <summary className="ec-sidebar-advanced-summary">Workflow &amp; export tools</summary>
      <div className="ec-sidebar-advanced-body">
        <p className="ec-help">
          Optional tools for turning the current conversation into a structured prompt, implementation task, or action summary; reviewing and recording a decision; and exporting saved work. You do not need these to chat or discuss.
        </p>
        <h3 className="ec-advanced-h">Prompt (reframed)</h3>
        <ReframedPromptPanel reframe={reframe} editablePrompt={editablePrompt} onPromptChange={setEditablePrompt} />
        <div className="ec-actions">
          <button type="button" className="ec-btn ec-btn-secondary" onClick={onReframe} disabled={loading || isRoomActive}>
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
            disabled={loading || isRoomActive}
          >
            Generate handoff prompt
          </button>
          <button type="button" className="ec-btn ec-btn-secondary" onClick={onCompress} disabled={loading || isRoomActive}>
            Compress to action summary
          </button>
        </div>
        <CompressionPanel result={compression} />
        <h3 className="ec-advanced-h">Template summary (legacy)</h3>
        <p className="ec-help">Optional extractive summary of existing replies, using deterministic rules rather than another model call. For a model-generated combined answer, use Synthesize in Room &amp; activity.</p>
        <button type="button" className="ec-btn ec-btn-secondary" onClick={onConferOnRecommendation}
          disabled={loading || isRoomActive || pendingAgentSend || !currentRunId || !providerRuns.some(r => ["success", "ok"].includes(r.status) && r.output)}>
          Build template summary
        </button>
        <h3 className="ec-advanced-h">Saved outputs</h3>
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
          <button type="button" className="ec-btn ec-btn-secondary" onClick={onExportMarkdown} disabled={loading || isRoomActive}>
            Export Markdown
          </button>
          <button type="button" className="ec-btn ec-btn-secondary" onClick={onExportJson} disabled={loading || isRoomActive}>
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
  );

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
          <h1 className="ec-login-title">Multi-Agent Chat</h1><button className="ec-btn ec-btn-ghost" type="button" aria-pressed={viewPreferences.theme === "dark"} onClick={toggleTheme}>{viewPreferences.theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}</button>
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
                  disabled={loading || isRoomActive}
                />
              </label>
              <label className="ec-input-wrap">
                <span className="ec-label">Password</span>
                <input
                  type="password"
                  className="ec-input"
                  value={loginPassword}
                  onChange={(e) => setLoginPassword(e.target.value)}
                  disabled={loading || isRoomActive}
                />
              </label>
              <button type="button" className="ec-btn ec-btn-primary ec-btn-block" onClick={onLogin} disabled={loading || isRoomActive}>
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
    <div className="ec-shell ec-chat-shell" style={{"--ec-chats-width": `${fittedWidths.chatsWidth}px`, "--ec-activity-width": `${fittedWidths.activityWidth}px`, "--ec-settings-width": `${fittedWidths.settingsWidth}px`} as CSSProperties}>
      {navOpen && <aside id="chat-history-panel" className="ec-sidebar ec-chat-nav" aria-label="Navigation">
        <div className="ec-sidebar-brand"><span>Chats</span><div className="ec-panel-header-actions">

          <button className="ec-icon-btn" type="button" onClick={() => setNavOpen(false)} aria-label="Hide chat menu">×</button>
        </div></div>
        <button type="button" className="ec-btn ec-btn-primary ec-btn-sidebar-primary" onClick={onNewChat} disabled={loading || isRoomActive}>
          New chat
        </button>
        <button
          type="button"
          className="ec-btn ec-btn-ghost ec-btn-sidebar-secondary"
          onClick={() => void refreshRuns().catch(err => setChatBulkError(err instanceof Error ? err.message : "Failed to refresh chat history"))}
          disabled={loading || isRoomActive}
        >
          Refresh chat history
        </button>
        <p className="ec-sidebar-refresh-help">Reloads saved chats. Does not rerun models or erase messages.</p>

        <div className="ec-chat-bulk">
          <label className="ec-chat-select-all"><input type="checkbox" checked={allChatsSelected} disabled={loading || isRoomActive || !chatRoots.length} onChange={() => setSelectedChatIds(allChatsSelected ? [] : chatRoots.map(conversationKey))} /> Select all</label>
          <span className="ec-help" role="status">{selectedChatIds.length} selected</span>
          <div className="ec-chat-bulk-actions">
            <button className="ec-btn ec-btn-secondary ec-btn-small" type="button" disabled={loading || isRoomActive || !selectedChatIds.length} onClick={() => void onExportSelectedChats()}>Export Markdown</button>
            <button className="ec-btn ec-btn-secondary ec-btn-small ec-delete-chats" type="button" disabled={loading || isRoomActive || !selectedChatIds.length} onClick={() => void onDeleteSelectedChats()}>Delete selected</button>
          </div>
          {chatBulkStatus && <p className="ec-help" role="status">{chatBulkStatus}</p>}
          {chatBulkError && <p className="ec-error-banner ec-bulk-error" role="alert">{chatBulkError}</p>}
        </div>
        <nav className="ec-sidebar-chats" aria-label="Recent chats">
          {chatRoots.length === 0 ? <p className="ec-sidebar-empty">No chats yet</p> :
            chatRoots.map(run => (
              <div key={conversationKey(run)} className="ec-sidebar-chat-row">
                <input type="checkbox" aria-label={`Select chat: ${runPreview(run)}`} checked={selectedChatIds.includes(conversationKey(run))} disabled={loading || isRoomActive} onChange={() => toggleChatSelection(conversationKey(run))} />
                <button type="button" className={`ec-sidebar-chat-item ${sidebarRunIsActive(run) ? "is-active" : ""}`} disabled={loading || isRoomActive} onClick={() => { if (window.innerWidth < 920) setNavOpen(false); void selectRun(run); }}>
                  <span className="ec-sidebar-chat-preview">{runPreview(run)}</span>
                  {fmtDate(run.created_at) && <span className="ec-sidebar-chat-time">{fmtDate(run.created_at)}</span>}
                </button>
              </div>
            ))
          }
        </nav>

        {advancedSection}

        <div className="ec-sidebar-footer">
          <div className="ec-sidebar-account">
            {authStatus?.auth_enabled ? (
              <>
                <span className="ec-sidebar-account-user" title={authStatus.username ?? ""}>
                  {authStatus.username ?? "Signed in"}
                </span>
                <button type="button" className="ec-btn ec-btn-ghost ec-btn-tiny" onClick={onLogout} disabled={loading || isRoomActive}>
                  Log out
                </button>
              </>
            ) : (
              <span className="ec-muted ec-sidebar-account-local">Local</span>
            )}
          </div>
          <p className="ec-sidebar-status-line" title={`${getApiBaseUrl()} — private/LAN only`}>
            {apiBaseShort()} · private use
          </p>
        </div>
      </aside>}
      {navOpen && <PanelResizeHandle panel="chats" panelId="chat-history-panel" width={fittedWidths.chatsWidth} onResize={width => setPanelWidth("chatsWidth", width)} />}
      <div className="ec-workspace">
      <header className="ec-topbar">
        <button className="ec-icon-btn" type="button" aria-expanded={navOpen} onClick={() => { if (!navOpen && window.innerWidth < 920) setActivityOpen(false); setNavOpen(v => !v); }} aria-label="Toggle chat menu">☰</button>
        <div className="ec-topbar-title"><strong>Multi-Agent Chat</strong><span>{localState?.connected ? "Local runtime connected" : "Local-first workspace"}</span></div>
        <button className="ec-btn ec-btn-ghost ec-top-control ec-theme-btn" type="button" aria-label={viewPreferences.theme === "dark" ? "Switch to light mode" : "Switch to dark mode"} aria-pressed={viewPreferences.theme === "dark"} title={viewPreferences.theme === "dark" ? "Light mode" : "Dark mode"} onClick={toggleTheme}>{viewPreferences.theme === "dark" ? "☀ Light" : "☾ Dark"}</button>
        <button className="ec-btn ec-btn-ghost ec-top-control" type="button" onClick={() => setAgentRoomOpen(true)}>Settings</button>
        <button className="ec-btn ec-btn-ghost ec-top-control" type="button" aria-expanded={activityOpen} onClick={() => { if (!activityOpen && window.innerWidth < 920) setNavOpen(false); setActivityOpen(v => !v); }}>Room &amp; activity</button>
      </header>
      <div className="ec-chat-grid">
      <div className="ec-main">
        <div className="ec-main-inner">
          <div className="ec-conversation-scroll">
            {!currentRunId ? (
              <div className="ec-empty-state">
                <h2 className="ec-empty-title">What should the models help with?</h2>
                <p className="ec-empty-sub">
                  Ask your selected local models a question. Compare independent replies, run peer discussion, or ask a model for synthesis.
                </p>
                {selectedProviderIds.length === 0 && <div className="ec-start-actions"><button type="button" className="ec-btn ec-btn-primary" onClick={() => setAgentRoomOpen(true)}>Connect local models</button><button type="button" className="ec-btn ec-btn-ghost" onClick={() => applyAgentPreset("balanced")}>Try mock demo</button></div>}
                <div className="ec-empty-chips">
                  {EXAMPLE_CHIPS.map((ex) => (
                    <button
                      key={ex.label}
                      type="button"
                      className="ec-chip"
                      onClick={() => setRawAsk(ex.text)}
                    >
                      {ex.label}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="ec-conversation-col">
                {displayTurns.length === 0 ? (
                  <p className="ec-muted ec-conversation-wait" role="status">
                    Loading conversation…
                  </p>
                ) : null}
                {displayTurns.map((bundle, turnIdx) => {
                  const isLastTurn = turnIdx === displayTurns.length - 1;
                  const prs = bundle.provider_runs;
                  const messages = deliberations[bundle.run.id]?.messages ?? [];
                  const timeline = completedTimeline(prs, messages);
                  const live = isLastTurn && isRoomActive ? liveMessageEvents(activity, bundle.run.id, prs, messages) : [];
                  return (
                    <div key={bundle.run.id} className="ec-conversation-turn">
                      <article className="ec-msg ec-msg-user">
                        <div className="ec-msg-label">You</div>
                        <div className="ec-msg-body">{bundle.run.raw_ask}</div>
                      </article>
                      {timeline.length === 0 && live.length === 0 && isLastTurn && (
                        <p className="ec-muted ec-conversation-wait">{pendingAgentSend ? "Waiting for your external provider consent…" : isRoomActive || loading ? "Waiting for replies…" : currentDeliberation?.cancelled ? "Room stopped before replies arrived." : "No replies recorded."}</p>
                      )}
                      {timeline.map(item => {
                        if (item.kind === "answer") {
                          const pr = item.data;
                          const name = pr.model && pr.provider_id.startsWith("local_") ? pr.model : providerDisplayName(pr.provider_id);
                          const isErr = !["success", "ok"].includes(pr.status) || (pr.error && !pr.output);
                          return (
                            <article key={`answer-${pr.id}`} className={`ec-participant ${isErr ? "is-error" : ""}`}>
                              <div className="ec-participant-head">
                                <span className="ec-participant-name">{name}</span>
                                {!isErr && pr.output ? (
                                  <CopyButton
                                    label="text"
                                    text={pr.output}
                                    onError={setError}
                                    className="ec-btn ec-btn-ghost ec-btn-tiny"
                                  />
                                ) : null}
                              </div>
                              {isErr ? (
                                <p className="ec-participant-error">
                                  {pr.error ? agentFriendlyError(name, pr.error) : `${name} had an issue.`}
                                </p>
                              ) : (
                                <MarkdownResponse className="ec-participant-body" text={pr.output ?? ""} />
                              )}
                              <p className="ec-participant-meta">{metricsText(pr)} · {pr.status}</p>
                              {isErr && pr.error ? (
                                <details className="ec-participant-details">
                                  <summary>Details</summary>
                                  <pre className="ec-msg-pre ec-msg-pre-tight">{pr.error}</pre>
                                </details>
                              ) : null}
                              {!isErr && pr.output ? (
                                <details className="ec-participant-details">
                                  <summary>Details</summary>
                                  <p className="ec-participant-meta">
                                    {[
                                      pr.provider_role
                                        ? `Internal routing: ${PROVIDER_ROLE_LABELS[pr.provider_role] ?? pr.provider_role}`
                                        : "",
                                      pr.model ? `Model: ${pr.model}` : "",
                                      pr.status ? `Status: ${pr.status}` : "",
                                    ]
                                      .filter(Boolean)
                                      .join(" · ") || "No extra metadata."}
                                  </p>
                                </details>
                              ) : null}
                            </article>
                          );
                        }
                        const msg = item.data;
                        return (
                        <article key={`discussion-${msg.id}`} className={`ec-participant ${msg.phase === "synthesis" ? "ec-synthesis-result" : ""} ${msg.status !== "success" ? "is-error" : ""}`}>
                          <div className="ec-participant-head"><span className="ec-participant-name">{msg.phase === "peer_review" ? `Discussion · message ${msg.round_index}` : "Model synthesis"} · {msg.model ?? providerDisplayName(msg.provider_id)}</span>
                            {msg.output && <CopyButton label="text" text={msg.output} onError={setError} className="ec-btn ec-btn-ghost ec-btn-tiny"/>}
                          </div>
                          {msg.output && <MarkdownResponse className="ec-participant-body" text={msg.output} />}
                          {msg.error && <p className="ec-participant-error">{msg.error}</p>}
                          <p className="ec-participant-meta">{msg.status} · {metricsText(msg)}</p>
                        </article>
                        );
                      })}
                      {live.map(event => (
                        <article key={event.id} className="ec-participant ec-live-message" role="status">
                          <div className="ec-participant-head"><span className="ec-participant-name">{event.model || providerDisplayName(event.provider_id!)}{event.phase === "peer_review" ? ` · Discussion message ${event.round_index}` : " · Independent answer"}</span></div>
                          <p className="ec-participant-meta">{event.stage === "queued" ? "Waiting for available request slot" : event.phase === "peer_review" ? "Reading/responding to peers (request dispatched)" : "Response request dispatched"}</p>
                          {event.detail && <p className="ec-help">{event.detail}</p>}
                          <span className="ec-live-indicator" aria-hidden="true" />
                        </article>
                      ))}
                      {isLastTurn && (
                        <>
                        {currentDeliberation?.cancelled && <p className="ec-help" role="status">Room stopped. Completed results are retained.</p>}
                        {(synthesis || savedJointMarkdown) && <details className="ec-joint-simple">
                          <summary className="ec-joint-role">Template summary (legacy tool, not a model response)</summary>
                          {synthesis ? (
                            <>
                              <MarkdownResponse className="ec-joint-main" text={synthesis.best_answer} />
                              <details className="ec-joint-fold">
                                <summary>Key reasons</summary>
                                <MarkdownResponse className="ec-joint-text" text={synthesis.why} />
                                {synthesis.missing_assumptions ? (
                                  <MarkdownResponse className="ec-joint-text" text={synthesis.missing_assumptions} />
                                ) : null}
                              </details>
                              <details className="ec-joint-fold">
                                <summary>Disagreements &amp; caveats</summary>
                                <MarkdownResponse className="ec-joint-text" text={synthesis.important_disagreements} />
                                <MarkdownResponse className="ec-joint-text" text={synthesis.risk} />
                              </details>
                              <div className="ec-joint-next">
                                <span className="ec-joint-next-label">Next step</span>
                                <MarkdownResponse className="ec-joint-text" text={synthesis.best_next_action} />
                              </div>
                              <details className="ec-joint-fold">
                                <summary>Technical</summary>
                                <p className="ec-muted">
                                  {synthesis.confidence} · {synthesis.evidence_quality}
                                </p>
                              </details>
                              <CopyButton
                                label="recommendation"
                                text={[
                                  synthesis.best_answer,
                                  synthesis.why,
                                  synthesis.important_disagreements,
                                  synthesis.missing_assumptions,
                                  synthesis.risk,
                                  synthesis.best_next_action,
                                ].join("\n\n")}
                                onError={setError}
                                className="ec-btn ec-btn-ghost ec-btn-tiny"
                              />
                            </>
                          ) : savedJointMarkdown ? (
                            <MarkdownResponse text={savedJointMarkdown} />
                          ) : (
                            <p className="ec-muted ec-joint-empty">No legacy extractive summary yet.</p>
                          )}
                        </details>}
                        </>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="ec-footer-stack">
            {error ? <div className="ec-error-banner ec-error-sticky">{error}</div> : null}
            <div className="ec-composer ec-composer-minimal">
              <p className="ec-room-summary" title={roomSummary}>
                {roomSummary}
              </p>
              <RawAskInput
                value={rawAsk}
                onChange={setRawAsk}
                label="Message"
                hideLabel
                helperText={null}
                placeholder="Message the models in this room…"
                className="ec-composer-textarea"
              />
              <div className="ec-composer-actions ec-composer-actions-row">
                <button
                  type="button"
                  className="ec-btn ec-btn-ghost"
                  onClick={() => setAgentRoomOpen(true)}
                  aria-expanded={agentRoomOpen}
                >
                  Models &amp; settings
                </button>
                {pendingAgentSend ? (
                  <><button
                    type="button"
                    className="ec-btn ec-btn-secondary"
                    onClick={onContinueToAgents}
                    disabled={loading || !externalProviderConfirm}
                  >
                    Continue
                  </button><button className="ec-btn ec-btn-ghost" type="button" onClick={() => {setPendingAgentSend(false); setPendingAction(null); setExternalProviderConfirm(false); setError(null);}}>Cancel pending action</button></>
                ) : null}
                {isRoomActive && <span className="ec-muted" role="status">Room running…</span>}
                {isRoomActive && <button className="ec-btn ec-btn-secondary ec-stop-room" type="button" disabled={stopping} onClick={() => void onStopRoom()}>{stopping ? "Stopping…" : "Stop entire room"}</button>}
                <button
                  type="button"
                  className="ec-btn ec-btn-primary ec-composer-ask"
                  onClick={onSendToAgents}
                  disabled={loading || isRoomActive || pendingAgentSend}
                >
                  Ask
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
      {activityOpen && <PanelResizeHandle panel="activity" panelId="room-activity-panel" width={fittedWidths.activityWidth} onResize={width => setPanelWidth("activityWidth", width)} />}
      {activityOpen && <aside id="room-activity-panel" className="ec-activity-panel" aria-label="Room controls and agent activity">
        <div className="ec-activity-header"><div><h2>Room &amp; activity</h2><p className="ec-help">Manage the current turn</p></div><div className="ec-panel-header-actions">

          <button className="ec-icon-btn" type="button" onClick={() => setActivityOpen(false)} aria-label="Close room and activity panel">×</button>
        </div></div>
        <section className="ec-deliberation-controls" aria-label="Current turn controls">
          <h2>Room controls</h2>
          {currentRunId ? <>
            <span className="ec-muted">Successful discussion messages: {currentDeliberation?.messages.filter(m => m.phase === "peer_review" && m.status === "success").length ?? 0} total</span>
            {currentDeliberation?.discussion_batch_start != null && <div className="ec-discussion-progress">
              <label>Latest discussion: {currentDeliberation.discussion_batch_success_count ?? 0}/{currentDeliberation.discussion_batch_limit ?? 10} messages</label>
              <progress aria-label="Latest discussion progress" value={currentDeliberation.discussion_batch_success_count ?? 0} max={currentDeliberation.discussion_batch_limit ?? 10} />
              {(currentDeliberation.discussion_batch_attempt_count ?? 0) > (currentDeliberation.discussion_batch_success_count ?? 0) && <span className="ec-help">{currentDeliberation.discussion_batch_attempt_count} attempts (successful, pending or failed)</span>}
            </div>}
            {currentParticipants.length > 0 && <label className="ec-input-wrap ec-turn-synth-select"><span className="ec-label">Synthesis model</span><select aria-label="Synthesizer for this turn" className="ec-select" value={currentParticipants.some(r=>r.provider_id === (turnSynthesizerId || synthesizerId)) ? turnSynthesizerId || synthesizerId : currentParticipants[0].provider_id} disabled={loading || isRoomActive || pendingAgentSend} onChange={e=>setTurnSynthesizerId(e.target.value)}>{[...new Set(currentParticipants.map(r=>r.provider_id))].map(id=><option key={id} value={id}>{providerDisplayName(id)}</option>)}</select></label>}
            <button className="ec-btn ec-btn-secondary" type="button" disabled={loading || isRoomActive || pendingAgentSend || !currentDeliberation || successfulParticipants < 2} onClick={() => void onRoomAction("discuss")}>Discuss again</button>
            <button className="ec-btn ec-btn-secondary" type="button" disabled={loading || isRoomActive || pendingAgentSend || !currentDeliberation || successfulParticipants === 0} onClick={() => void onRoomAction("synthesize")}>Synthesize</button>
            {excludedParticipants.map(r => <p key={r.provider_id} className="ec-help"><strong>{r.model || providerDisplayName(r.provider_id)}</strong>: {!providers.some(p => p.provider_id === r.provider_id && p.enabled) ? "Unavailable in the current runtime." : r.error ? agentFriendlyError(providerDisplayName(r.provider_id), r.error) : `No successful initial reply (${r.status}).`} Not included in further discussion.</p>)}
            <p className="ec-help">{isRoomActive ? `Current action in progress. ${successfulParticipants} successful reply/replies available so far.` : successfulParticipants < 2 ? "Discuss requires at least two successful model replies." : "Discuss again adds up to 10 more messages as peers respond. Synthesize asks the selected model to combine the conversation."}</p>
          </> : <p className="ec-help">Send a message to use discussion and synthesis.</p>}
        </section>
        <section className="ec-activity-events" aria-label="Agent activity">
        <h2>Agent activity</h2>
        <p className="ec-help">Recorded request events. Running means dispatched; the model runtime may still schedule inference.</p>
        {activityError ? <p className="ec-help" role="status">Activity could not be loaded.</p> : null}
        {!activity.length && !activityError && <p className="ec-help">Send a message to see actual model task events here. Earlier runs may have no activity record.</p>}
        <ol className="ec-activity-list" aria-live="polite">
          {activity.map(event => <li key={event.id} className={`ec-event ec-event-${event.stage}`}>
            <div className="ec-event-main"><strong>{event.model || (event.provider_id ? providerDisplayName(event.provider_id) : "Room")}</strong><span>{event.stage.replace(/_/g, " ")}</span></div>
            <p>{fmtDate(event.created_at)}{event.phase ? ` · ${event.phase === "peer_review" ? "discussion" : event.phase.replace(/_/g, " ")}` : ""}{event.phase === "peer_review" && event.round_index != null ? ` · message index ${event.round_index}` : ""}{(["succeeded", "failed", "timeout", "cancelled", "blocked"].includes(event.stage) && event.provider_id) ? ` · ${metricsText(event)}` : ""}</p>
            {event.detail ? <p>{event.detail}</p> : null}
          </li>)}
        </ol>
        </section>
      </aside>}
      </div></div>

      {agentRoomOpen ? (
        <>
          <button
            type="button"
            className="ec-drawer-scrim"
            aria-label="Close Agent room"
            onClick={() => setAgentRoomOpen(false)}
          />
          <div id="settings-panel" className="ec-agent-room-panel" role="dialog" aria-modal="true" aria-labelledby="agent-room-title">
            <PanelResizeHandle panel="settings" panelId="settings-panel" width={fittedWidths.settingsWidth} onResize={width => setPanelWidth("settingsWidth", width)} />
            {agentRoomPanel}
          </div>
        </>
      ) : null}
    </div>
  );
}
