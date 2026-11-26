import { useRef } from "react";

export function formatTime(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

interface PlayerProps {
  songId: string;
  duration: number | null;
  onTimeChange: (time: number) => void;
}

export default function Player({ songId, duration, onTimeChange }: PlayerProps) {
  const audioRef = useRef<HTMLAudioElement>(null);

  function reportTime() {
    onTimeChange(audioRef.current?.currentTime ?? 0);
  }

  return (
    <section className="player" aria-label="Audio player">
      <audio
        ref={audioRef}
        controls
        preload="metadata"
        src={`/api/songs/${encodeURIComponent(songId)}/audio`}
        onTimeUpdate={reportTime}
        onSeeked={reportTime}
        onPlay={reportTime}
      >
        Your browser does not support audio playback.
      </audio>
      {duration && duration > 0 ? (
        <span className="player-timing mono">{formatTime(duration)}</span>
      ) : null}
    </section>
  );
}
