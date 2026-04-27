import type { Sensitivity } from "../types";

interface SensitivitySelectorProps {
  value: Sensitivity;
  onChange: (value: Sensitivity) => void;
}

const levels: Sensitivity[] = [
  "shareable",
  "project-related",
  "work-related",
  "private",
  "sensitive",
];

export function SensitivitySelector({ value, onChange }: SensitivitySelectorProps) {
  return (
    <label>
      Sensitivity
      <select
        style={{ marginLeft: 8 }}
        value={value}
        onChange={(event) => onChange(event.target.value as Sensitivity)}
      >
        {levels.map((level) => (
          <option key={level} value={level}>
            {level}
          </option>
        ))}
      </select>
    </label>
  );
}
