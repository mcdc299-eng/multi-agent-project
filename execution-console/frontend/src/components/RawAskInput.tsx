interface RawAskInputProps {
  value: string;
  onChange: (value: string) => void;
  /** Defaults to chat-oriented label */
  label?: string;
  placeholder?: string;
  /** If null, no helper line is shown */
  helperText?: string | null;
}

export function RawAskInput({
  value,
  onChange,
  label = "Message",
  placeholder = "Ask your agents something…",
  helperText = "Be specific about goal, constraints, and what a good answer looks like.",
}: RawAskInputProps) {
  return (
    <div className="ec-stack">
      <label className="ec-input-wrap">
        <span className="ec-label">{label}</span>
        <textarea
          className="ec-textarea ec-chat-textarea"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder={placeholder}
        />
      </label>
      {helperText ? <p className="ec-help">{helperText}</p> : null}
    </div>
  );
}
