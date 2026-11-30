import type { DisplayMode } from "../types";

export type ChordComplexity = "basic" | "precise";

export function mapComplexityToMode(value: ChordComplexity): DisplayMode {
  return value === "basic" ? "intermediate" : "advanced";
}

interface Props {
  value: ChordComplexity;
  onChange: (value: ChordComplexity) => void;
}

export default function ChordComplexity({ value, onChange }: Props) {
  return (
    <div className="complexity-control" role="group" aria-label="Chord complexity">
      {(["basic", "precise"] as const).map((option) => (
        <button
          key={option}
          type="button"
          aria-pressed={value === option}
          className={value === option ? "is-active" : ""}
          onClick={() => onChange(option)}
        >
          {option === "basic" ? "Basic" : "Precise"}
        </button>
      ))}
    </div>
  );
}
