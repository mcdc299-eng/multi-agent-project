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
  if (!reframe) {
    return <p>Reframed prompt will appear here.</p>;
  }

  return (
    <div>
      <p>
        <strong>Desired Outcome:</strong> {reframe.desired_outcome}
      </p>
      <label>
        Reframed Prompt (editable)
        <textarea
          style={{ width: "100%", minHeight: 150, marginTop: 8 }}
          value={editablePrompt}
          onChange={(event) => onPromptChange(event.target.value)}
        />
      </label>
    </div>
  );
}
