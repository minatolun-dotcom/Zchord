interface Props {
  tab: "chord" | "capo";
  chordShift: number;
  capoShift: number;
  keyLabel: string;
  onTabChange: (tab: "chord" | "capo") => void;
  onChordShiftChange: (value: number) => void;
  onCapoShiftChange: (value: number) => void;
}

export default function TransposeControl({
  tab,
  chordShift,
  capoShift,
  keyLabel,
  onTabChange,
  onChordShiftChange,
  onCapoShiftChange,
}: Props) {
  const shift = tab === "chord" ? chordShift : capoShift;
  const change = (delta: number) => {
    const next = Math.max(-12, Math.min(12, shift + delta));
    if (tab === "chord") onChordShiftChange(next);
    else onCapoShiftChange(next);
  };

  return (
    <div className="transpose-control" role="group" aria-label="Transpose">
      <span className="transpose-label">Transpose</span>
      <div className="transpose-tabs" role="tablist" aria-label="Transpose mode">
        {(["chord", "capo"] as const).map((name) => (
          <button
            key={name}
            type="button"
            role="tab"
            aria-selected={tab === name}
            className={tab === name ? "is-active" : ""}
            onClick={() => onTabChange(name)}
          >
            {name === "chord" ? "Chord" : "Capo"}
          </button>
        ))}
      </div>
      <div className="transpose-stepper">
        <button
          type="button"
          aria-label={tab === "chord" ? "Transpose down" : "Capo down"}
          onClick={() => change(-1)}
        >
          −
        </button>
        <strong className="mono" data-testid="key-label">{keyLabel}</strong>
        <button
          type="button"
          aria-label={tab === "chord" ? "Transpose up" : "Capo up"}
          onClick={() => change(1)}
        >
          +
        </button>
      </div>
    </div>
  );
}
