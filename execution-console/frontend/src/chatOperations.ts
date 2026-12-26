import type { AgentActivityEvent, DeliberationMessage, ProviderRunRecord, RunRecord } from "./types";

export function conversationKey(run: RunRecord) {
  return run.conversation_id || run.id;
}

/** One item per entire conversation, preferring its actual root record. */
export function conversationRoots(runs: RunRecord[]): RunRecord[] {
  const byId = new Map<string, RunRecord>();
  for (const run of runs) {
    const key = conversationKey(run);
    const current = byId.get(key);
    if (!current || (run.id === key && current.id !== key)) byId.set(key, run);
  }
  return [...byId.values()];
}

export function retainExistingSelections(selected: string[], runs: RunRecord[]) {
  const ids = new Set(runs.map(conversationKey));
  return selected.filter(id => ids.has(id));
}

/** Latest events for each model request; completed rows suppress stale placeholders. */
export function liveMessageEvents(events: AgentActivityEvent[], runId: string, answers: ProviderRunRecord[], messages: DeliberationMessage[]) {
  const latest = new Map<string, AgentActivityEvent>();
  for (const event of events) {
    if (event.run_id !== runId || !event.provider_id || !["answer", "peer_review"].includes(event.phase ?? "")) continue;
    const key = `${event.provider_id}:${event.phase}:${event.round_index ?? 0}`;
    const previous = latest.get(key);
    if (!previous || event.id > previous.id) latest.set(key, event);
  }
  return [...latest.values()].filter(event =>
    (event.stage === "queued" || event.stage === "running") &&
    (event.phase === "answer"
      ? !answers.some(row => row.provider_id === event.provider_id)
      : !messages.some(row => row.phase === "peer_review" && row.round_index === event.round_index && row.provider_id === event.provider_id))
  ).sort((a, b) => a.id - b.id);
}

export function downloadConversationMarkdown(sections: string[], date = new Date()) {
  const blob = new Blob([sections.join("\n\n---\n\n")], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `multi-agent-${sections.length === 1 ? "chat" : "chats"}-${date.toISOString().slice(0,10)}.md`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Keep answer and discussion messages in actual recorded completion order. */
export function completedTimeline(answers: ProviderRunRecord[], messages: DeliberationMessage[]) {
  return [
    ...answers.map(data => ({kind: "answer" as const, data})),
    ...messages.map(data => ({kind: "discussion" as const, data})),
  ].sort((a, b) => a.data.created_at.localeCompare(b.data.created_at));
}
