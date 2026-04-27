import type { ImplementationTaskResponse, ImplementationTarget } from "../types";

interface ImplementationHandoffPanelProps {
  target: ImplementationTarget;
  onTargetChange: (value: ImplementationTarget) => void;
  task: ImplementationTaskResponse | null;
}

const targets: ImplementationTarget[] = ["cursor", "copilot", "claude_code", "codex_cli"];

export function ImplementationHandoffPanel({
  target,
  onTargetChange,
  task,
}: ImplementationHandoffPanelProps) {
  const copyPrompt = async () => {
    if (!task) {
      return;
    }
    await navigator.clipboard.writeText(task.implementation_prompt);
  };

  return (
    <div>
      <label>
        Implementation Target
        <select
          style={{ marginLeft: 8 }}
          value={target}
          onChange={(event) => onTargetChange(event.target.value as ImplementationTarget)}
        >
          {targets.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </label>
      {task ? (
        <div style={{ marginTop: 12 }}>
          <button type="button" onClick={copyPrompt}>
            Copy Prompt
          </button>
          <pre style={{ whiteSpace: "pre-wrap" }}>{task.implementation_prompt}</pre>
        </div>
      ) : (
        <p>Implementation prompt will appear here.</p>
      )}
    </div>
  );
}
