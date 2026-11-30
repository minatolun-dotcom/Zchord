import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";

export function formatTime(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

const SPEEDS = [0.75, 1, 1.25];

function Icon({ name }: { name: "back" | "play" | "pause" | "forward" | "loop" }) {
  const paths = {
    back: <path d="M11 6 5 12l6 6M19 6l-6 6 6 6" />,
    play: <path d="M8 5.5 19 12 8 18.5z" fill="currentColor" stroke="none" />,
    pause: <path d="M9 6v12M15 6v12" />,
    forward: <path d="m13 6 6 6-6 6M5 6l6 6-6 6" />,
    loop: <path d="M17 3l3 3-3 3M7 21l-3-3 3-3M20 6H7a4 4 0 0 0-4 4v1M4 18h13a4 4 0 0 0 4-4v-1" />,
  }[name];
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      {paths}
    </svg>
  );
}

interface PlayerProps {
  songId: string;
  duration: number | null;
  onTimeChange: (time: number) => void;
  /** Shared with the timeline so its animation can read the real audio clock. */
  audioRef?: RefObject<HTMLAudioElement | null>;
  /** Optional local blob URL; without it the server audio route is used. */
  src?: string;
}

export default function Player({ songId, duration, onTimeChange, audioRef: sharedRef, src }: PlayerProps) {
  const internalRef = useRef<HTMLAudioElement | null>(null);
  const audioRef = sharedRef ?? internalRef;
  const [playing, setPlaying] = useState(false);
  const [speedIndex, setSpeedIndex] = useState(1);
  const [looping, setLooping] = useState(false);
  const [elapsed, setElapsed] = useState(0);

  function reportTime() {
    const time = audioRef.current?.currentTime ?? 0;
    setElapsed(time);
    onTimeChange(time);
  }

  function togglePlay() {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused) {
      void audio.play().then(() => setPlaying(true)).catch(() => setPlaying(false));
    } else {
      audio.pause();
      setPlaying(false);
    }
  }

  function seek(delta: number) {
    const audio = audioRef.current;
    if (!audio) return;
    audio.currentTime = Math.max(0, Math.min(audio.duration || duration || 0, audio.currentTime + delta));
    reportTime();
  }

  function cycleSpeed() {
    const next = (speedIndex + 1) % SPEEDS.length;
    setSpeedIndex(next);
    if (audioRef.current) audioRef.current.playbackRate = SPEEDS[next];
  }

  function toggleLoop() {
    const next = !looping;
    setLooping(next);
    if (audioRef.current) audioRef.current.loop = next;
  }

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (["INPUT", "TEXTAREA", "SELECT", "BUTTON"].includes(target.tagName) ||
          target.isContentEditable)
      ) {
        return;
      }
      const element = audioRef.current;
      if (!element) return;
      switch (event.key) {
        case " ":
          event.preventDefault();
          togglePlay();
          break;
        case "ArrowLeft":
          event.preventDefault();
          seek(-10);
          break;
        case "ArrowRight":
          event.preventDefault();
          seek(10);
          break;
        case "ArrowUp":
          event.preventDefault();
          element.volume = Math.min(1, Math.round((element.volume + 0.1) * 10) / 10);
          break;
        case "ArrowDown":
          event.preventDefault();
          element.volume = Math.max(0, Math.round((element.volume - 0.1) * 10) / 10);
          break;
        default:
          break;
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  const total = duration && duration > 0 ? duration : 0;

  return (
    <section className="transport" aria-label="Audio player">
      <audio
        ref={audioRef}
        preload="metadata"
        className="transport-audio"
        src={src ?? `/api/songs/${encodeURIComponent(songId)}/audio`}
        onTimeUpdate={reportTime}
        onSeeked={reportTime}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
      >
        Your browser does not support audio playback.
      </audio>

      <div className="transport-row">
        <button className="transport-btn" type="button" aria-label="Back ten seconds" onClick={() => seek(-10)}>
          <Icon name="back" />
        </button>
        <button className="transport-btn transport-btn--play" type="button" aria-label={playing ? "Pause" : "Play"} onClick={togglePlay}>
          <Icon name={playing ? "pause" : "play"} />
        </button>
        <button className="transport-btn" type="button" aria-label="Forward ten seconds" onClick={() => seek(10)}>
          <Icon name="forward" />
        </button>

        <div className="transport-progress">
          <input
            type="range"
            min={0}
            max={total || 1}
            step="0.1"
            value={Math.min(elapsed, total || 1)}
            aria-label="Playback position"
            onChange={(event) => {
              const value = Number(event.target.value);
              if (audioRef.current) audioRef.current.currentTime = value;
              setElapsed(value);
              onTimeChange(value);
            }}
          />
          <span className="transport-time mono">
            {formatTime(elapsed)} / {formatTime(total)}
          </span>
        </div>

        <button className="transport-chip mono" type="button" aria-label="Playback speed" onClick={cycleSpeed}>
          {SPEEDS[speedIndex]}×
        </button>
        <button
          className={`transport-chip${looping ? " is-active" : ""}`}
          type="button"
          aria-label="Loop playback"
          aria-pressed={looping}
          onClick={toggleLoop}
        >
          <Icon name="loop" />
        </button>
      </div>
    </section>
  );
}
