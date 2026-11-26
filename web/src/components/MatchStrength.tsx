/** Bounded match score; deliberately never shown as a probability or percentage. */
export default function MatchStrength({ value }: { value?: number | null }) {
  const shown =
    typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1
      ? value.toFixed(2)
      : "—";
  return (
    <span
      className="match-strength"
      data-testid="match-strength"
      title="Match strength is a bounded score from the analysis, not a probability."
    >
      <span className="key-label">Match strength</span>
      <strong className="mono">{shown}</strong>
    </span>
  );
}
