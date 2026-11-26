import { formatTime } from "./Player";
import type { ChordSegment } from "../types";

const ROOTS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];
const QUALITIES = ["", "m", "7", "maj7", "m7", "sus2", "sus4", "dim", "aug", "add9"];
const CHORDS = ["N", ...ROOTS.flatMap((root) => QUALITIES.map((quality) => root + quality))];

interface ChordTimelineProps {
  segments: ChordSegment[];
  currentTime: number;
  duration: number;
  activeIndex: number;
  editingIndex: number | null;
  saving: boolean;
  error: string | null;
  onEdit: (index: number) => void;
  onCancel: () => void;
  onChoose: (chord: string) => void;
}

export default function ChordTimeline({
  segments,
  currentTime,
  duration,
  activeIndex,
  editingIndex,
  saving,
  error,
  onEdit,
  onCancel,
  onChoose,
}: ChordTimelineProps) {
  const total = Math.max(
    duration,
    segments.length ? segments[segments.length - 1].end : 0,
    1,
  );
  const editing = editingIndex === null ? null : segments[editingIndex];

  return (
    <div className="timeline-wrap">
      <div className="timeline" role="group" aria-label="Chord timeline">
        {segments.map((segment, index) => (
          <button
            key={`${segment.start}-${index}`}
            type="button"
            className={[
              "chord-block",
              index === activeIndex ? "is-active" : "",
              index === editingIndex ? "is-editing" : "",
            ]
              .filter(Boolean)
              .join(" ")}
            style={{ flexGrow: Math.max(0.6, (segment.end - segment.start) / total) }}
            aria-label={`Change chord ${segment.chord} at ${formatTime(segment.start)}`}
            aria-current={index === activeIndex ? "true" : undefined}
            onClick={() => onEdit(index)}
          >
            {formatTime(segment.start)} {segment.chord}
          </button>
        ))}
        {activeIndex >= 0 ? (
          <span
            className="playhead"
            style={{ left: `${Math.min(100, (currentTime / total) * 100)}%` }}
            aria-hidden="true"
          />
        ) : null}
      </div>

      {editing ? (
        <div
          className="chord-picker"
          role="group"
          aria-label="Choose a replacement chord"
        >
          <div className="chord-picker-head">
            <h3>
              Replace {editing.chord} at {formatTime(editing.start)}
            </h3>
            <button
              className="text-button"
              type="button"
              onClick={onCancel}
              disabled={saving}
            >
              Cancel
            </button>
          </div>
          <p className="picker-caption">
            Only the chord changes. The position in the song stays as detected.
          </p>
          <div className="chord-options" role="listbox" aria-label="Chords">
            {CHORDS.map((chord) => (
              <button
                key={chord}
                type="button"
                role="option"
                aria-selected={chord === editing.chord}
                disabled={saving}
                onClick={() => onChoose(chord)}
              >
                {chord}
              </button>
            ))}
          </div>
          {error ? (
            <p className="error-note" role="alert">
              {error}
            </p>
          ) : null}
          {saving ? <p className="pending-note mono">Saving correction…</p> : null}
        </div>
      ) : null}
    </div>
  );
}
