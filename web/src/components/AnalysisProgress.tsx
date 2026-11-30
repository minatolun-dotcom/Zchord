interface Props {
  progress?: number | null;
  stage?: string | null;
}

/** Honest, coarse progress: a percentage plus what the backend is doing. */
export default function AnalysisProgress({ progress, stage }: Props) {
  const value = Math.min(100, Math.max(0, Math.round((progress ?? 0) * 100)));
  return (
    <div className="analysis-progress" role="status" aria-live="polite">
      <div className="analysis-progress-head">
        <strong className="mono">{value}%</strong>
        <span>{stage ?? "Starting analysis"}</span>
      </div>
      <div className="analysis-progress-track">
        <div className="analysis-progress-fill" style={{ transform: `scaleX(${value / 100})` }} />
      </div>
    </div>
  );
}
