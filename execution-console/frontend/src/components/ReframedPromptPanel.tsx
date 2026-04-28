import type { ReframeResponse } from "../types";

interface ReframedPromptPanelProps {
  reframe: ReframeResponse | null;
  editablePrompt: string;
  onPromptChange: (value: string) => void;
}

export function ReframedPromptPanel({
  reframe,
  editablePrompt,
  onPromptChange,
}: ReframedPromptPanelProps) {
  const hasPrompt = editablePrompt.trim().length > 0;

  if (!reframe && !hasPrompt) {
    return <p className="ec-muted">Reframed prompt will appear after you reframe or send a chat.</p>;
  }

  return (
    <div className="ec-stack">
      {reframe ? (
        <p>
          <strong>Desired Outcome:</strong> {reframe.desired_outcome}
        </p>
      ) : (
        <p className="ec-muted">Structured prompt on the server (edit below, then Reframe again to regenerate metadata).</p>
      )}
      <label className="ec-input-wrap">
        <span className="ec-label">Reframed prompt (editable)</span>
        <textarea
          className="ec-textarea"
          style={{ minHeight: 150 }}
          value={editablePrompt}
          onChange={(event) => onPromptChange(event.target.value)}
        />
      </label>
    </div>
  );
}
