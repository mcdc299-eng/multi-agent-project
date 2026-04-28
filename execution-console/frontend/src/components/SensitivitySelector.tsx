import type { Sensitivity } from "../types";

interface SensitivitySelectorProps {
  value: Sensitivity;
  onChange: (value: Sensitivity) => void;
  /** Shorter label for bottom composer */
  compact?: boolean;
}

const levels: Sensitivity[] = [
  "shareable",
  "project-related",
  "work-related",
  "private",
  "sensitive",
];

export function SensitivitySelector({ value, onChange, compact = false }: SensitivitySelectorProps) {
  return (
    <label className="ec-input-wrap">
      <span className={compact ? "ec-label ec-label-compact" : "ec-label"} title="How carefully to treat content sent to external agents">
        {compact ? "Sensitivity" : "Sensitivity (external agents)"}
      </span>
      <select
        className="ec-select"
        value={value}
        onChange={(event) => onChange(event.target.value as Sensitivity)}
        aria-label="Sensitivity for external agents"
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
