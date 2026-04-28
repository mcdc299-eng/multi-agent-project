interface RawAskInputProps {
  value: string;
  onChange: (value: string) => void;
  /** Defaults to chat-oriented label; use empty string + hideLabel for composer */
  label?: string;
  placeholder?: string;
  /** If null, no helper line is shown */
  helperText?: string | null;
  /** Visually hide label but keep for screen readers */
  hideLabel?: boolean;
  className?: string;
}

export function RawAskInput({
  value,
  onChange,
  label = "Message",
  placeholder = "Ask the models in this room…",
  helperText = "Be specific about goal, constraints, and what a good answer looks like.",
  hideLabel = false,
  className = "",
}: RawAskInputProps) {
  return (
    <div className="ec-stack">
      <label className="ec-input-wrap">
        <span className={hideLabel ? "ec-sr-only" : "ec-label"}>{label || "Message"}</span>
        <textarea
          className={`ec-textarea ec-chat-textarea ${className}`.trim()}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder={placeholder}
          rows={hideLabel ? 3 : undefined}
        />
      </label>
      {helperText ? <p className="ec-help">{helperText}</p> : null}
    </div>
  );
}
