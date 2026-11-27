import { useEffect, useRef } from "react";
import { chordIdentity } from "../chordSimplification";
import { formatTime } from "./Player";
import type { ChordSegment } from "../types";

const ROOTS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];
const QUALITIES = ["", "m", "7", "maj7", "m7", "sus2", "sus4", "dim", "aug", "add9"];
const CHORDS = ["N", ...ROOTS.flatMap((root) => QUALITIES.map((quality) => root + quality))];

export const PIXELS_PER_SECOND = 24;
export const MIN_BLOCK_WIDTH_PX = 72;
export const TIMELINE_GAP_PX = 2;
export const BEAT_CELL_WIDTH_PX = 56;
const MONO_CHAR_WIDTH_PX = 8.2;
const BLOCK_PADDING_PX = 16;

export interface BeatCell {
  beat: number;
  time: number;
  segmentIndex: number;
  chord: string;
  showChord: boolean;
}

/** One cell per beat; a chord is named on its first beat, later beats stay blank. */
export function beatCells(segments: ChordSegment[], bpm: number | null | undefined): BeatCell[] {
  if (!bpm || bpm <= 0 || segments.length === 0) return [];
  const beatSeconds = 60 / bpm;
  const lastEnd = segments[segments.length - 1].end;
  const total = Math.max(1, Math.ceil(lastEnd / beatSeconds));
  const hasPhraseFlags = segments.some(
    (segment) => typeof (segment as { startsPhrase?: unknown }).startsPhrase === "boolean",
  );
  // A real chord boundary belongs to the nearest beat, not to whatever segment
  // happens to cover the beat's left edge.
  const phraseStarts = new Map<number, number>();
  if (hasPhraseFlags) {
    segments.forEach((segment, index) => {
      if ((segment as { startsPhrase?: boolean }).startsPhrase !== true) return;
      const beat = Math.min(total - 1, Math.max(0, Math.round(segment.start / beatSeconds)));
      phraseStarts.set(beat, index);
    });
  }
  let previousIdentity: string | null = null;
  return Array.from({ length: total }, (_, beat) => {
    const time = beat * beatSeconds;
    const startingIndex = phraseStarts.get(beat);
    let segmentIndex = startingIndex ?? segments.findIndex(
      (segment) => time >= segment.start && time < segment.end,
    );
    if (segmentIndex < 0) {
      segmentIndex = 0;
      for (let index = segments.length - 1; index >= 0; index -= 1) {
        if (segments[index].start <= time) {
          segmentIndex = index;
          break;
        }
      }
    }
    const segment = segments[segmentIndex];
    const identity = chordIdentity(segment.chord);
    const showChord = hasPhraseFlags
      ? startingIndex === segmentIndex
      : identity !== previousIdentity;
    previousIdentity = identity;
    return {
      beat,
      time,
      segmentIndex,
      chord: segment.chord,
      showChord,
    };
  });
}

export function blockWidth(segment: ChordSegment): number {
  const byDuration = Math.max(0, segment.end - segment.start) * PIXELS_PER_SECOND;
  const byLabel = segment.chord.length * MONO_CHAR_WIDTH_PX + BLOCK_PADDING_PX;
  return Math.ceil(Math.max(MIN_BLOCK_WIDTH_PX, byDuration, byLabel));
}

export function playheadOffsetPx(segments: ChordSegment[], currentTime: number): number {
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

function barBoundaries(segments: ChordSegment[], bpm?: number | null): number[] {
  if (!bpm || bpm <= 0 || segments.length === 0) return [];
  const barSeconds = (4 * 60) / bpm;
  const lastEnd = segments[segments.length - 1].end;
  const times: number[] = [];
  for (let time = barSeconds; time < lastEnd; time += barSeconds) times.push(time);
  return times;
}

interface ChordTimelineProps {
  segments: ChordSegment[];
  currentTime: number;
  activeIndex: number;
  bpm?: number | null;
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
  activeIndex,
  bpm,
  editingIndex,
  saving,
  error,
  onEdit,
  onCancel,
  onChoose,
}: ChordTimelineProps) {
  const timelineRef = useRef<HTMLDivElement>(null);
  const cells = beatCells(segments, bpm);
  const useBeatGrid = cells.length > 0;
  const widths = segments.map(blockWidth);
  const editing = editingIndex === null ? null : segments[editingIndex];
  const activeBeat = useBeatGrid
    ? Math.min(cells.length - 1, Math.max(0, Math.floor(currentTime / (60 / (bpm as number)))))
    : -1;
  const activeElementIndex = useBeatGrid ? activeBeat : activeIndex;
  const bars = useBeatGrid
    ? cells.filter((cell) => cell.beat > 0 && cell.beat % 4 === 0)
    : barBoundaries(segments, bpm).map((time) => ({ beat: 0, time, segmentIndex: 0, chord: "", showChord: false }));

  useEffect(() => {
    const timeline = timelineRef.current;
    const active = timeline?.children[activeElementIndex] as HTMLElement | undefined;
    if (!timeline || !active || activeElementIndex < 0) return;
    const left = active.offsetLeft + active.offsetWidth / 2 - timeline.clientWidth / 2;
    if (typeof timeline.scrollTo === "function") {
      timeline.scrollTo({ left: Math.max(0, left), behavior: "smooth" });
    } else {
      timeline.scrollLeft = Math.max(0, left);
    }
  }, [activeElementIndex, segments.length]);

  const playheadLeft = useBeatGrid
    ? activeBeat * (BEAT_CELL_WIDTH_PX + TIMELINE_GAP_PX) +
      (Math.min(1, Math.max(0, currentTime / (60 / (bpm as number)) - activeBeat))) *
        BEAT_CELL_WIDTH_PX
    : playheadOffsetPx(segments, currentTime);

  return (
    <div className="timeline-wrap">
      <div
        ref={timelineRef}
        className={`timeline${useBeatGrid ? " timeline--beats" : ""}`}
        role="group"
        aria-label="Chord timeline"
        tabIndex={0}
      >
        {useBeatGrid
          ? cells.map((cell) => (
              <button
                key={cell.beat}
                type="button"
                className={[
                  "beat-cell",
                  cell.beat === activeBeat ? "is-active" : "",
                  cell.beat % 4 === 0 ? "is-bar-start" : "",
                  cell.segmentIndex === editingIndex ? "is-editing" : "",
                ]
                  .filter(Boolean)
                  .join(" ")}
                style={{ flex: `0 0 ${BEAT_CELL_WIDTH_PX}px` }}
                aria-label={
                  cell.showChord
                    ? `Change chord ${cell.chord} at ${formatTime(cell.time)}`
                    : `Continuation of ${cell.chord}, beat ${cell.beat + 1}`
                }
                aria-current={cell.beat === activeBeat ? "true" : undefined}
                onClick={() => onEdit(cell.segmentIndex)}
              >
                {cell.showChord ? cell.chord : ""}
              </button>
            ))
          : segments.map((segment, index) => (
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
                {segment.chord}
              </button>
            ))}
        {bars.map((bar) => (
          <span
            key={useBeatGrid ? `beat-${bar.beat}` : `time-${bar.time}`}
            className="bar-line"
            style={{
              left: useBeatGrid
                ? `${bar.beat * (BEAT_CELL_WIDTH_PX + TIMELINE_GAP_PX) - TIMELINE_GAP_PX / 2}px`
                : `${playheadOffsetPx(segments, bar.time)}px`,
            }}
            aria-hidden="true"
          />
        ))}
        {useBeatGrid && activeBeat >= 0 ? (
          <span
            className="beat-highlight"
            style={{
              width: `${BEAT_CELL_WIDTH_PX}px`,
              transform: `translateX(${activeBeat * (BEAT_CELL_WIDTH_PX + TIMELINE_GAP_PX)}px)`,
            }}
            aria-hidden="true"
          />
        ) : null}
        {activeElementIndex >= 0 && segments.length ? (
          <span className="playhead" style={{ left: `${playheadLeft}px` }} aria-hidden="true" />
        ) : null}
      </div>

      {editing ? (
        <div className="chord-picker" role="group" aria-label="Choose a replacement chord">
          <div className="chord-picker-head">
            <h3>
              Replace {editing.chord} at {formatTime(editing.start)}
            </h3>
            <button className="text-button" type="button" onClick={onCancel} disabled={saving}>
              Cancel
            </button>
          </div>
          <p className="picker-caption">Only the chord changes. The position stays as detected.</p>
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
          {error ? <p className="error-note" role="alert">{error}</p> : null}
          {saving ? <p className="pending-note mono">Saving correction…</p> : null}
        </div>
      ) : null}
    </div>
  );
}
