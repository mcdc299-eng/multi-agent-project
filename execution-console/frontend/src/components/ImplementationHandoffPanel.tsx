import type { ImplementationTaskResponse, ImplementationTarget } from "../types";
import { CopyButton } from "./CopyButton";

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
  return (
    <div>
      <label className="ec-input-wrap">
        <span className="ec-label">Implementation Target</span>
        <select
          className="ec-select"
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
        <div className="ec-stack" style={{ marginTop: 12 }}>
          <CopyButton
            label="prompt"
            text={task.implementation_prompt}
            onError={(_message) => {
              // no-op, parent handles copy errors in main UI; keep local fallback quiet
            }}
          />
          <pre className="ec-pre">{task.implementation_prompt}</pre>
        </div>
      ) : (
        <p className="ec-muted">Implementation prompt will appear here.</p>
      )}
    </div>
  );
}
