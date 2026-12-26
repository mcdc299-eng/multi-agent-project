import { useCallback, useEffect, useState, useRef } from "react";

import {
  discoverLocalModels, getLocalModels, saveLocalSettings, testLocalModel, getRunActivity,
  compressPersistedRun,
  createRun,
  exportRunJson,
  exportRunMarkdown,
  fanoutRun,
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
  ChatMode,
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

/** User-facing room behavior labels; values stay ChatMode for API mapping. */
const ROOM_BEHAVIORS: { value: ChatMode; roomLabel: string; hint: string }[] = [
  {
    value: "ask_individually",
    roomLabel: "Models answer separately",
    hint: "Each selected model replies on its own. Use “Build combined recommendation” for a room consensus.",
  },
  {
    value: "debate_options",
    roomLabel: "Models offer different angles",
    hint: "Models respond independently; confer manually when you want one joint recommendation.",
  },
  {
    value: "confer_and_recommend",
    roomLabel: "Build a combined recommendation",
    hint: "After replies, a joint recommendation is built automatically from the models in the room.",
  },
  {
    value: "solve_together",
    roomLabel: "Build a proposed next step",
    hint: "Like confer: joint recommendation focuses on a coordinated plan forward.",
  },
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

function runTypeToChatMode(rt: RunType): ChatMode {
  switch (rt) {
    case "research":
      return "ask_individually";
    case "critique":
      return "debate_options";
    case "decision":
      return "confer_and_recommend";
    case "implementation":
      return "solve_together";
    default:
      return "confer_and_recommend";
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
  return `${displayName} could not finish a reply.`;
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
  const [navOpen, setNavOpen] = useState(() => window.innerWidth >= 920);
  const [activityOpen, setActivityOpen] = useState(() => window.innerWidth >= 1120);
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
    setExternalProviderConfirm(false);
    setPendingAgentSend(false);
    setAgentPresetKey("custom");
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
      setChatMode(runTypeToChatMode(latest.run.run_type));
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
      setChatMode(runTypeToChatMode(run.run_type));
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
    }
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

  const buildRoles = (): Record<string, ProviderRole> =>
    Object.fromEntries(
      selectedProviderIds.map((id) => [
        id,
        providerRoles[id] ?? DEFAULT_FANOUT_ROLES[id] ?? "researcher",
      ]),
    ) as Record<string, ProviderRole>;

  const runFanoutAndMaybeConfer = async (runId: string, pol: ProviderPolicyResponse | null, confirmed = false) => {
    if (!pol) throw new Error("Could not verify provider policy. No message was sent.");
    const needsExternalConfirm =
      Boolean(pol?.requires_any_confirmation) &&
      selectedProviderIds.some(
        (id) => providers.find((p) => p.provider_id === id)?.requires_external_network,
      );
    if (needsExternalConfirm && !confirmed) {
      setError("Confirm external models in Settings, close Settings, then tap Continue.");
      setPendingAgentSend(true);
      setAgentRoomOpen(true);
      return false;
    }
    const confirmedExternalSend = confirmed;
    setExternalProviderConfirm(false);
    await fanoutRun(runId, selectedProviderIds, buildRoles(), {
      external_provider_confirmation: confirmedExternalSend,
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
            : "Joint recommendation could not be created. Try “Build combined recommendation”.",
        );
      }
    } else {
      setSynthesis(null);
      setSavedJointMarkdown(null);
    }
    try {
      const threadAfter = await getConversationThread(runId);
      setConversationThread(threadAfter.turns);
      const last = threadAfter.turns[threadAfter.turns.length - 1];
      if (last.run.id === runId) {
        setProviderRuns(last.provider_runs);
      }
    } catch {
      /* ignore thread refresh errors */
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
      setError("Select at least one model in Agent room.");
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
      await runFanoutAndMaybeConfer(currentRunId, pol, externalProviderConfirm);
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
      setError("Choose models in Settings or start the mock demo.");
      setAgentRoomOpen(true);
      return;
    }
    setLoading(true);
    setError(null);
    setExternalProviderConfirm(false);
    setPendingAgentSend(false);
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
      try {
        const t = await getConversationThread(currentRunId);
        setConversationThread(t.turns);
      } catch {
        /* ignore */
      }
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
          try { setProviders(await listProviders()); await refreshRuns(); }
          catch (err) { setError(err instanceof Error ? err.message : "Failed to load providers"); }
        }
      }
    })();
    return () => { cancelled = true; };
  }, [authStatus]);

  useEffect(() => {
    setActivity([]); setActivityError(false);
    if (!currentRunId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function poll() {
      try {
        const data = await getRunActivity(currentRunId!);
        if (!cancelled) { setActivity(data.events); setActivityError(false); }
      } catch {
        if (!cancelled) setActivityError(true);
      } finally {
        if (!cancelled && loading) timer = setTimeout(poll, 700);
      }
    }
    void poll();
    return () => { cancelled = true; if (timer) clearTimeout(timer); };
  }, [currentRunId, loading]);

  useEffect(() => {
    setExternalProviderConfirm(false);
  }, [selectedProviderIds, currentRunId]);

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
  const activeConversationId =
    conversationThread?.[0]?.run.conversation_id ??
    currentRun?.conversation_id ??
    currentRunId ??
    undefined;
  const sidebarRunIsActive = (run: RunRecord) =>
    run.id === currentRunId ||
    (!!activeConversationId &&
      (run.conversation_id === activeConversationId || run.id === activeConversationId));

  const displayTurns: ConversationTurnBundle[] =
    conversationThread && conversationThread.length > 0
      ? conversationThread
      : currentRunId && currentRun
        ? [{ run: currentRun, provider_runs: providerRuns }]
        : [];

  const selectedAgentCount = selectedProviderIds.length;
  const behaviorLabel = ROOM_BEHAVIORS.find((r) => r.value === chatMode)?.roomLabel ?? "";
  const roomSummary = `${selectedProviderIds.length ? selectedProviderIds.map(providerDisplayName).join(", ") : "No models selected"} · ${behaviorLabel} · ${sensitivity}`;

  const agentRoomPanel = (
    <div className="ec-agent-room-inner">
      <div className="ec-agent-room-header">
        <h2 id="agent-room-title" className="ec-agent-room-title">
          Settings
        </h2>
        <button
          type="button"
          className="ec-btn ec-btn-ghost ec-agent-room-close"
          onClick={() => setAgentRoomOpen(false)}
          aria-label="Close Agent room"
        >
          Close
        </button>
      </div>
      <p className="ec-agent-room-intro">
        Choose local models and configure this chat. Hosted providers are optional and follow the privacy settings.
      </p>

      <section className="ec-local-setup">
        <div className="ec-settings-title"><h3>Local models</h3><span className={localState?.connected ? "ec-online" : "ec-muted"}>{localBusy ? "Checking…" : localState?.connected ? "Connected" : "Not connected"}</span></div>
        <p className="ec-help">Use a trusted local-only runtime on the backend computer; never point it at a cloud proxy. No hosted connection is required.</p>
        <label className="ec-input-wrap"><span className="ec-label">Runtime</span>
          <select className="ec-select" value={localBackend} disabled={localBusy || loading} onChange={e => { const value = e.target.value as LocalBackend; setLocalBackend(value); setLocalUrl(value === "ollama" ? "http://127.0.0.1:11434" : "http://127.0.0.1:1234"); }}>
            <option value="ollama">Ollama</option><option value="openai-compatible">OpenAI-compatible local server</option>
          </select>
        </label>
        <label className="ec-input-wrap"><span className="ec-label">Local endpoint</span><input className="ec-input" value={localUrl} onChange={e => setLocalUrl(e.target.value)} disabled={localBusy || loading}/></label>
        <div className="ec-actions"><button className="ec-btn ec-btn-primary" type="button" onClick={() => void refreshLocal(true)} disabled={localBusy || loading}>Save &amp; discover</button><button className="ec-btn ec-btn-secondary" type="button" onClick={() => void refreshLocal()} disabled={localBusy || loading}>Refresh models</button></div>
        {localError ? <p className="ec-help" role="status">{localError}</p> : null}
        {localState?.models.length ? <><label className="ec-input-wrap"><span className="ec-label">Test a discovered model</span><select className="ec-select" value={localTestId} disabled={localBusy || loading} onChange={e => setLocalTestId(e.target.value)}>{localState.models.map(m => <option key={m.provider_id} value={m.provider_id}>{m.display_name}</option>)}</select></label><button type="button" className="ec-btn ec-btn-secondary" onClick={() => void runLocalTest()} disabled={localBusy || !localTestId || loading}>Test connection</button></> : <p className="ec-help">No models discovered yet. Install or start your model runtime, then refresh.</p>}
        {localTest ? <p className="ec-help" role="status">{localTest.status === "success" ? "Test succeeded" : "Test failed"}{localTest.latency_ms != null ? ` · ${localTest.latency_ms} ms` : ""}{localTest.error ? `: ${localTest.error}` : ""}</p> : null}
        <button className="ec-btn ec-btn-ghost" type="button" onClick={() => applyAgentPreset("balanced")} disabled={loading || localBusy}>Use mock demo instead</button>
      </section>
      <label className="ec-input-wrap">
        <span className="ec-label">Room behavior</span>
        <select
          className="ec-select"
          value={chatMode}
          onChange={(e) => setChatMode(e.target.value as ChatMode)}
          disabled={loading}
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
        <span className="ec-label">Room preset</span>
        <select
          className="ec-select"
          value={agentPresetKey}
          onChange={(e) => applyAgentPreset(e.target.value)}
          disabled={loading}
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

      {providerPolicy && providerPolicy.requires_any_confirmation ? (
        <div className="ec-external-warn">
          <strong>External models need confirmation</strong>
          <p>
            This conversation is classified as <code>{providerPolicy.sensitivity}</code>. Confirm before its current
            message and any included prior conversation context are sent to selected external AI providers.
          </p>
          <ul>
            {providerPolicy.decisions
              .filter((d) => d.requires_confirmation)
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
              disabled={loading}
            />
            <span>I understand this sends this message and included conversation context to the selected external AI providers.</span>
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
      <summary className="ec-sidebar-advanced-summary">Advanced tools</summary>
      <div className="ec-sidebar-advanced-body">
        <p className="ec-help">
          Structured prompt, compression, handoff, formal completion, exports. Technical ids may appear below.
        </p>
        <h3 className="ec-advanced-h">Prompt (reframed)</h3>
        <ReframedPromptPanel reframe={reframe} editablePrompt={editablePrompt} onPromptChange={setEditablePrompt} />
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
    <div className="ec-shell ec-chat-shell">
      {navOpen && <aside className="ec-sidebar ec-chat-nav" aria-label="Navigation">
        <div className="ec-sidebar-brand">Chats <button className="ec-icon-btn" type="button" onClick={() => setNavOpen(false)} aria-label="Hide chat menu">×</button></div>
        <button type="button" className="ec-btn ec-btn-primary ec-btn-sidebar-primary" onClick={onNewChat} disabled={loading}>
          New chat
        </button>
        <button
          type="button"
          className="ec-btn ec-btn-ghost ec-btn-sidebar-secondary"
          onClick={() => void refreshRuns()}
          disabled={loading}
        >
          Refresh
        </button>

        <nav className="ec-sidebar-chats" aria-label="Recent chats">
          {runs.length === 0 ? (
            <p className="ec-sidebar-empty">No chats yet</p>
          ) : (
            runs.filter((run, i, all) => all.findIndex(r => (r.conversation_id ?? r.id) === (run.conversation_id ?? run.id)) === i).map((run) => (
              <button
                type="button"
                key={run.id}
                className={`ec-sidebar-chat-item ${sidebarRunIsActive(run) ? "is-active" : ""}`}
                disabled={loading} onClick={() => { if (window.innerWidth < 920) setNavOpen(false); void selectRun(run); }}
              >
                <span className="ec-sidebar-chat-preview">{runPreview(run)}</span>
                {fmtDate(run.created_at) ? (
                  <span className="ec-sidebar-chat-time">{fmtDate(run.created_at)}</span>
                ) : null}
              </button>
            ))
          )}
        </nav>

        {advancedSection}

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
              <span className="ec-muted ec-sidebar-account-local">Local</span>
            )}
          </div>
          <p className="ec-sidebar-status-line" title={`${getApiBaseUrl()} — private/LAN only`}>
            {apiBaseShort()} · private use
          </p>
        </div>
      </aside>}
      <div className="ec-workspace">
      <header className="ec-topbar">
        <button className="ec-icon-btn" type="button" aria-expanded={navOpen} onClick={() => setNavOpen(v => !v)} aria-label="Toggle chat menu">☰</button>
        <div className="ec-topbar-title"><strong>Multi-Agent Chat</strong><span>{localState?.connected ? "Local runtime connected" : "Local-first workspace"}</span></div>
        <button className="ec-btn ec-btn-ghost ec-top-control" type="button" onClick={() => setAgentRoomOpen(true)}>Settings</button>
        <button className="ec-btn ec-btn-ghost ec-top-control" type="button" aria-expanded={activityOpen} onClick={() => setActivityOpen(v => !v)}>Activity</button>
      </header>
      <div className="ec-chat-grid">
      <div className="ec-main">
        <div className="ec-main-inner">
          <div className="ec-conversation-scroll">
            {!currentRunId ? (
              <div className="ec-empty-state">
                <h2 className="ec-empty-title">What should the models help with?</h2>
                <p className="ec-empty-sub">
                  Ask your selected local models a question. Compare their replies or generate a combined recommendation.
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
                  return (
                    <div key={bundle.run.id} className="ec-conversation-turn">
                      <article className="ec-msg ec-msg-user">
                        <div className="ec-msg-label">You</div>
                        <div className="ec-msg-body">{bundle.run.raw_ask}</div>
                      </article>
                      {prs.length === 0 ? (
                        isLastTurn ? (
                          <p className="ec-muted ec-conversation-wait">Waiting for replies…</p>
                        ) : null
                      ) : (
                        prs.map((pr) => {
                          const name = pr.model && pr.provider_id.startsWith("local_") ? pr.model : providerDisplayName(pr.provider_id);
                          const isErr = pr.status === "error" || (pr.error && !pr.output);
                          return (
                            <article key={pr.id} className={`ec-participant ${isErr ? "is-error" : ""}`}>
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
                                <div className="ec-participant-body">{pr.output}</div>
                              )}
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
                                      pr.latency_ms != null ? `${pr.latency_ms} ms` : "",
                                      pr.status ? `Status: ${pr.status}` : "",
                                    ]
                                      .filter(Boolean)
                                      .join(" · ") || "No extra metadata."}
                                  </p>
                                </details>
                              ) : null}
                            </article>
                          );
                        })
                      )}
                      {isLastTurn ? (
                        <section className="ec-joint-simple">
                          <div className="ec-joint-role">Combined recommendation</div>
                          {synthesis ? (
                            <>
                              <div className="ec-joint-main">{synthesis.best_answer}</div>
                              <details className="ec-joint-fold">
                                <summary>Key reasons</summary>
                                <div className="ec-joint-text">{synthesis.why}</div>
                                {synthesis.missing_assumptions ? (
                                  <div className="ec-joint-text">{synthesis.missing_assumptions}</div>
                                ) : null}
                              </details>
                              <details className="ec-joint-fold">
                                <summary>Disagreements &amp; caveats</summary>
                                <div className="ec-joint-text">{synthesis.important_disagreements}</div>
                                <div className="ec-joint-text">{synthesis.risk}</div>
                              </details>
                              <div className="ec-joint-next">
                                <span className="ec-joint-next-label">Next step</span>
                                <div className="ec-joint-text">{synthesis.best_next_action}</div>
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
                            <pre className="ec-msg-pre ec-msg-pre-plain">{savedJointMarkdown}</pre>
                          ) : (
                            <p className="ec-muted ec-joint-empty">No joint recommendation yet.</p>
                          )}
                          <button
                            type="button"
                            className="ec-btn ec-btn-secondary ec-btn-confer"
                            onClick={onConferOnRecommendation}
                            disabled={
                              loading ||
                              !currentRunId ||
                              !prs.some((r) => (r.status === "success" || r.status === "ok") && r.output)
                            }
                          >
                            Build combined recommendation
                          </button>
                        </section>
                      ) : null}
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
                  <button
                    type="button"
                    className="ec-btn ec-btn-secondary"
                    onClick={onContinueToAgents}
                    disabled={loading}
                  >
                    Continue
                  </button>
                ) : null}
                <button
                  type="button"
                  className="ec-btn ec-btn-primary ec-composer-ask"
                  onClick={onSendToAgents}
                  disabled={loading}
                >
                  Ask
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
      {activityOpen && <aside className="ec-activity-panel" aria-label="Agent activity">
        <div className="ec-activity-header"><div><h2>Agent activity</h2><p className="ec-help">Recorded runtime events</p></div><button className="ec-icon-btn" type="button" onClick={() => setActivityOpen(false)} aria-label="Close activity panel">×</button></div>
        {activityError ? <p className="ec-help" role="status">Activity could not be loaded.</p> : null}
        {!activity.length && !activityError && <p className="ec-help">Send a message to see actual model task events here. Earlier runs may have no activity record.</p>}
        <ol className="ec-activity-list" aria-live="polite">
          {activity.map(event => <li key={event.id} className={`ec-event ec-event-${event.stage}`}>
            <div className="ec-event-main"><strong>{event.model || (event.provider_id ? providerDisplayName(event.provider_id) : "Room")}</strong><span>{event.stage.replace(/_/g, " ")}</span></div>
            <p>{fmtDate(event.created_at)}{event.latency_ms != null ? ` · ${event.latency_ms} ms` : ""}</p>
            {event.detail ? <p>{event.detail}</p> : null}
          </li>)}
        </ol>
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
          <div className="ec-agent-room-panel" role="dialog" aria-modal="true" aria-labelledby="agent-room-title">
            {agentRoomPanel}
          </div>
        </>
      ) : null}
    </div>
  );
}
