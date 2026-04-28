interface RawAskInputProps {
  value: string;
  onChange: (value: string) => void;
}

export function RawAskInput({ value, onChange }: RawAskInputProps) {
  return (
    <div className="ec-stack">
      <label className="ec-input-wrap">
        <span className="ec-label">Raw Ask</span>
        <textarea
          className="ec-textarea"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder="Describe what you need done..."
        />
      </label>
      <p className="ec-help">
        Tip: include constraints, desired outcome, and what \"done\" looks like.
      </p>
    </div>
  );
}
