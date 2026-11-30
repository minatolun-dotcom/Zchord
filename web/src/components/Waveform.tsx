import { useEffect, useState } from "react";

interface Props {
  songId: string;
  duration: number | null;
  currentTime: number;
  peaks?: number[];
}

export default function Waveform({ songId, duration, currentTime, peaks: suppliedPeaks }: Props) {
  const [peaks, setPeaks] = useState<number[]>([]);

  useEffect(() => {
    if (suppliedPeaks) return;
    let active = true;
    fetch(`/api/songs/${encodeURIComponent(songId)}/waveform?points=320`)
      .then((response) => {
        if (!response.ok) throw new Error("waveform unavailable");
        return response.json() as Promise<unknown>;
      })
      .then((data) => {
        if (!active || !Array.isArray(data)) return;
        setPeaks(data.filter((value): value is number => typeof value === "number" && value >= 0));
      })
      .catch(() => {
        if (active) setPeaks([]);
      });
    return () => {
      active = false;
    };
  }, [songId, suppliedPeaks]);

  const progress = duration && duration > 0 ? Math.min(1, currentTime / duration) : 0;
  const count = peaks.length || 96;
  const bars = (suppliedPeaks ?? peaks).length
    ? suppliedPeaks ?? peaks
    : Array.from({ length: count }, (_, index) => 0.18 + 0.12 * Math.sin(index * 0.7));

  return (
    <div className="waveform" aria-hidden="true">
      <div className="waveform-bars">
        {bars.map((peak, index) => (
          <span
            key={index}
            className={index / count <= progress ? "waveform-bar is-played" : "waveform-bar"}
            style={{ height: `${Math.max(6, Math.min(100, peak * 100))}%` }}
          />
        ))}
      </div>
      <span className="waveform-line" style={{ transform: `translate3d(${progress * 100}%,0,0)` }} />
    </div>
  );
}
