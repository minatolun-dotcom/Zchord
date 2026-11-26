import { formatTime } from "./Player";
import type { ChordSegment } from "../types";

const ROOTS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];
const QUALITIES = ["", "m", "7", "maj7", "m7", "sus2", "sus4", "dim", "aug", "add9"];
const CHORDS = ["N", ...ROOTS.flatMap((root) => QUALITIES.map((quality) => root + quality))];

/** The ruler has a fixed scale so time always maps to the same horizontal distance. */
export const PIXELS_PER_SECOND = 24;
/** Even a one-frame chord gets enough room to show its time and symbol. */
export const MIN_BLOCK_WIDTH_PX = 72;
/** Mirrors `.timeline { gap: 2px }` in app.css. */
export const TIMELINE_GAP_PX = 2;
/** Mono advance at 0.85rem plus the block's horizontal padding. */
const MONO_CHAR_WIDTH_PX = 8.2;
const BLOCK_PADDING_PX = 16; // 2 × var(--space-2) horizontal padding

interface ChordTimelineProps {
  segments: ChordSegment[];
  currentTime: number;
  activeIndex: number;
  editingIndex: number | null;
  saving: boolean;
  error: string | null;
  onEdit: (index: number) => void;
  onCancel: () => void;
  onChoose: (chord: string) => void;
}

/** Width of one rendered block, with a label-readable floor. */
export function blockWidth(segment: ChordSegment): number {
  const label = `${formatTime(segment.start)} ${segment.chord}`;
  const byDuration = Math.max(0, segment.end - segment.start) * PIXELS_PER_SECOND;
  const byLabel = label.length * MONO_CHAR_WIDTH_PX + BLOCK_PADDING_PX;
  return Math.ceil(Math.max(MIN_BLOCK_WIDTH_PX, byDuration, byLabel));
}

/**
 * Playhead offset, derived from the geometry the ruler actually renders: every
 * earlier block (plus its gap) and the elapsed fraction of the current block.
 */
export function playheadOffsetPx(
  segments: ChordSegment[],
  currentTime: number,
): number {
  let offset = 0;
  for (const segment of segments) {
    const width = blockWidth(segment);
    const end = Math.max(segment.end, segment.start);
    if (currentTime < segment.start) return offset;
    if (currentTime < end) {
      const fraction = (currentTime - segment.start) / (end - segment.start || 1);
      return offset + fraction * width;
    }
    offset += width + TIMELINE_GAP_PX;
  }
  return Math.max(0, offset - TIMELINE_GAP_PX);
}

export default function ChordTimeline({
  segments,
  currentTime,
  activeIndex,
  editingIndex,
  saving,
  error,
  onEdit,
  onCancel,
  onChoose,
}: ChordTimelineProps) {
  const widths = segments.map(blockWidth);
  const editing = editingIndex === null ? null : segments[editingIndex];

  return (
    <div className="timeline-wrap">
      <div
        className="timeline"
        role="group"
        aria-label="Chord timeline"
        tabIndex={0}
      >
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
            style={{ width: `${widths[index]}px`, flex: `0 0 ${widths[index]}px` }}
            aria-label={`Change chord ${segment.chord} at ${formatTime(segment.start)}`}
            aria-current={index === activeIndex ? "true" : undefined}
            onClick={() => onEdit(index)}
          >
            {formatTime(segment.start)} {segment.chord}
          </button>
        ))}
        {activeIndex >= 0 && segments.length ? (
          <span
            className="playhead"
            style={{ left: `${playheadOffsetPx(segments, currentTime)}px` }}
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
