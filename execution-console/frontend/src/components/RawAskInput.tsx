interface RawAskInputProps {
  value: string;
  onChange: (value: string) => void;
}

export function RawAskInput({ value, onChange }: RawAskInputProps) {
  return (
    <div>
      <label>
        Raw Ask
        <textarea
          className="ec-textarea"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder="Describe what you need done..."
        />
      </label>
    </div>
  );
}
