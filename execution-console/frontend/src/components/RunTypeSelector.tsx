import type { RunType } from "../types";

interface RunTypeSelectorProps {
  value: RunType;
  onChange: (value: RunType) => void;
}

const runTypes: RunType[] = [
  "decision",
  "implementation",
  "architecture",
  "critique",
  "research",
];

export function RunTypeSelector({ value, onChange }: RunTypeSelectorProps) {
  return (
    <label className="ec-input-wrap">
      <span className="ec-label">Run Type</span>
      <select
        className="ec-select"
        value={value}
        onChange={(event) => onChange(event.target.value as RunType)}
      >
        {runTypes.map((runType) => (
          <option key={runType} value={runType}>
            {runType}
          </option>
        ))}
      </select>
    </label>
  );
}
