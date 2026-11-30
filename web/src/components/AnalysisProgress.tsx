import { useEffect, useState } from "react";

interface Props {
  progress?: number | null;
  stage?: string | null;
}

const STEPS: { label: string; detail: string }[] = [
  { label: "Getting audio", detail: "Downloading from YouTube…" },
  { label: "Reading audio", detail: "Checking the file and sample rate…" },
  { label: "Finding chords", detail: "Listening for chords and beats…" },
  { label: "Preparing timeline", detail: "Placing chords on the beat grid…" },
  { label: "Ready", detail: "Done" },
];

/** Honest, coarse progress: a percentage plus what the backend is doing. */
export default function AnalysisProgress({ progress, stage }: Props) {
  const value = Math.min(100, Math.max(0, Math.round((progress ?? 0) * 100)));
  const active = Math.max(
    0,
    STEPS.findIndex((step) => step.label === stage),
  );
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    setElapsed(0);
    const timer = window.setInterval(() => setElapsed((value) => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, [stage]);

  return (
    <div className="analysis-progress" role="status" aria-live="polite">
      <div className="analysis-progress-head">
        <strong className="mono">{value}%</strong>
        <span>{stage ?? "Starting analysis"}</span>
      </div>
      <div className="analysis-progress-track">
        <div className="analysis-progress-fill" style={{ transform: `scaleX(${value / 100})` }} />
      </div>
      <ol className="analysis-steps">
        {STEPS.map((step, index) => (
          <li
            key={step.label}
            className={index === active ? "is-active" : ""}
            aria-current={index === active ? "step" : undefined}
          >
            <span className="mono">{step.label}</span>
            <span className="analysis-step-detail">{step.detail}</span>
          </li>
        ))}
      </ol>
      {elapsed >= 5 && (
        <p className="analysis-progress-hint">
          Still working — {elapsed}s in this step. Long songs can take a minute.
        </p>
      )}
    </div>
  );
}
