import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";
import { chordIdentity } from "../chordSimplification";
import { formatTime } from "./Player";
import { METER_CONFIDENCE_THRESHOLD } from "../romanNumerals";
import type { ChordSegment, MeterInfo } from "../types";

const ROOTS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];
const QUALITIES = ["", "m", "7", "maj7", "m7", "sus2", "sus4", "dim", "aug", "add9"];
const CHORDS = ["N", ...ROOTS.flatMap((root) => QUALITIES.map((quality) => root + quality))];

export const PIXELS_PER_SECOND = 24;
export const MIN_BLOCK_WIDTH_PX = 72;
export const TIMELINE_GAP_PX = 2;
export const BEAT_CELL_WIDTH_PX = 56;
const MONO_CHAR_WIDTH_PX = 8.2;
const BLOCK_PADDING_PX = 16;
/** A quarter beat absorbs rounded-BPM drift without tinting a neighbouring beat. */
const BAR_TIME_TOLERANCE_BEATS = 0.25;

export interface BeatCell {
  beat: number;
  time: number;
  segmentIndex: number;
  chord: string;
  showChord: boolean;
  /** True when this beat's time is a detected bar start; tint only, no line. */
  isBarStart: boolean;
}

/** One cell per beat; a chord is named on its first beat, later beats stay blank. */
export function beatCells(
  segments: ChordSegment[],
  bpm: number | null | undefined,
  meter?: MeterInfo | null,
): BeatCell[] {
  if (!bpm || bpm <= 0 || segments.length === 0) return [];
  const beatSeconds = 60 / bpm;
  const barTimeTolerance = beatSeconds * BAR_TIME_TOLERANCE_BEATS;
  const lastEnd = segments[segments.length - 1].end;
  const total = Math.max(1, Math.ceil(lastEnd / beatSeconds));
  const barTimes =
    meter && meter.confidence >= METER_CONFIDENCE_THRESHOLD ? (meter.bar_times ?? []) : [];
  const hasPhraseFlags = segments.some(
    (segment) => typeof (segment as { startsPhrase?: unknown }).startsPhrase === "boolean",
  );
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
    const isBarStart = barTimes.some((barTime) => Math.abs(barTime - time) <= barTimeTolerance);
    previousIdentity = identity;
    return { beat, time, segmentIndex, chord: segment.chord, showChord, isBarStart };
  });
}

export function blockWidth(segment: ChordSegment): number {
  const byDuration = Math.max(0, segment.end - segment.start) * PIXELS_PER_SECOND;
  const byLabel = segment.chord.length * MONO_CHAR_WIDTH_PX + BLOCK_PADDING_PX;
  return Math.ceil(Math.max(MIN_BLOCK_WIDTH_PX, byDuration, byLabel));
}

function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(() =>
    typeof window !== "undefined" && typeof window.matchMedia === "function"
      ? window.matchMedia("(prefers-reduced-motion: reduce)")?.matches === true
      : false,
  );
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (!query) return;
    const onChange = () => setReduced(query.matches);
    query.addEventListener?.("change", onChange);
    return () => query.removeEventListener?.("change", onChange);
  }, []);
  return reduced;
}

interface ChordTimelineProps {
  audioRef?: RefObject<HTMLAudioElement | null>;
  songId?: string;
  segments: ChordSegment[];
  currentTime: number;
  activeIndex: number;
  bpm?: number | null;
  meter?: MeterInfo | null;
  editingIndex: number | null;
  saving: boolean;
  error: string | null;
  onEdit: (index: number) => void;
  onCancel: () => void;
  onChoose: (chord: string) => void;
}

export default function ChordTimeline({
  audioRef,
  songId,
  segments,
  currentTime,
  activeIndex,
  bpm,
  meter,
  editingIndex,
  saving,
  error,
  onEdit,
  onCancel,
  onChoose,
}: ChordTimelineProps) {
  const viewportRef = useRef<HTMLDivElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);
  const reducedMotion = useReducedMotion();
  const cells = beatCells(segments, bpm, meter);
  const useBeatGrid = cells.length > 0;
  const widths = segments.map(blockWidth);
  const editing = editingIndex === null ? null : segments[editingIndex];
  const activeBeat = useBeatGrid
    ? Math.min(cells.length - 1, Math.max(0, Math.floor(currentTime / (60 / (bpm as number)))))
    : -1;
  // With an audio clock available, the RAF loop owns the highlight directly so
  // it moves on every frame instead of at coarse, irregular timeupdate events.
  const animated = Boolean(audioRef && bpm && bpm > 0 && !reducedMotion && useBeatGrid);
  // One scroll surface, one animation loop. The viewport never moves; the
  // track is translated from the audio clock, without per-frame React renders.
  useEffect(() => {
    const viewport = viewportRef.current;
    const track = trackRef.current;
    if (!viewport || !track) return;
    const beatSeconds = bpm && bpm > 0 ? 60 / bpm : 0;
    const pitch = BEAT_CELL_WIDTH_PX + TIMELINE_GAP_PX;
    let width = 0;
    let lead = 0;
    const onResize = () => {
      width = viewport.clientWidth;
      // Symmetric padding lets the first and last beats reach the centre too.
      lead = beatSeconds ? Math.max(0, width / 2 - BEAT_CELL_WIDTH_PX / 2) : 0;
      track.style.paddingLeft = `${lead}px`;
      track.style.paddingRight = `${lead}px`;
    };
    onResize();

    const position = (time: number) => {
      if (!beatSeconds || !width) {
        track.style.transform = "translate3d(0,0,0)";
        return;
      }
      const maxOffset = Math.max(0, cells.length * pitch + lead * 2 - width);
      const desired = (time / beatSeconds) * pitch;
      const offset = Math.min(maxOffset, Math.max(0, desired));
      track.style.transform = `translate3d(${-offset}px,0,0)`;
    };

    position(audioRef?.current?.currentTime ?? 0);
    if (reducedMotion || !beatSeconds) return;

    const audio = audioRef?.current ?? null;
    const beatCells = Array.from(track.querySelectorAll<HTMLElement>(".beat-cell"));
    let activeCell = -1;
    const applyActive = (time: number) => {
      const beat = Math.min(beatCells.length - 1, Math.max(0, Math.floor(time / beatSeconds)));
      if (beat === activeCell) return;
      if (activeCell >= 0) {
        beatCells[activeCell]?.classList.remove("is-active");
        beatCells[activeCell]?.removeAttribute("aria-current");
      }
      beatCells[beat]?.classList.add("is-active");
      beatCells[beat]?.setAttribute("aria-current", "true");
      activeCell = beat;
    };
    applyActive(audio?.currentTime ?? 0);

    let frame: number | null = null;
    let playing = false;
    const tick = () => {
      const element = audioRef?.current;
      if (!playing || !element) {
        frame = null;
        return;
      }
      applyActive(element.currentTime);
      position(element.currentTime);
      frame = requestAnimationFrame(tick);
    };
    const start = () => {
      playing = true;
      if (frame === null) frame = requestAnimationFrame(tick);
    };
    const stop = () => {
      playing = false;
      if (frame !== null) {
        cancelAnimationFrame(frame);
        frame = null;
      }
    };
    const seeked = () => {
      const element = audioRef?.current;
      if (element) {
        applyActive(element.currentTime);
        position(element.currentTime);
      }
    };
    let resumeOnVisible = false;
    const visibility = () => {
      if (document.hidden) {
        resumeOnVisible = playing;
        stop();
      } else {
        seeked();
        if (resumeOnVisible) start();
        resumeOnVisible = false;
      }
    };

    audio?.addEventListener("play", start);
    audio?.addEventListener("pause", stop);
    audio?.addEventListener("ended", stop);
    audio?.addEventListener("seeked", seeked);
    window.addEventListener("resize", onResize);
    document.addEventListener("visibilitychange", visibility);
    if (audio && !audio.paused && !audio.ended) start();

    return () => {
      stop();
      audio?.removeEventListener("play", start);
      audio?.removeEventListener("pause", stop);
      audio?.removeEventListener("ended", stop);
      audio?.removeEventListener("seeked", seeked);
      window.removeEventListener("resize", onResize);
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [audioRef, songId, bpm, cells.length, reducedMotion]);

  // Reduced motion: reposition only on beat changes, never continuously.
  useEffect(() => {
    if (!reducedMotion || !useBeatGrid) return;
    const track = trackRef.current;
    if (!track) return;
    const viewport = viewportRef.current;
    const width = viewport?.clientWidth ?? 0;
    const pitch = BEAT_CELL_WIDTH_PX + TIMELINE_GAP_PX;
    const lead = Math.max(0, width / 2 - BEAT_CELL_WIDTH_PX / 2);
    track.style.paddingLeft = `${lead}px`;
    track.style.paddingRight = `${lead}px`;
    const maxOffset = Math.max(0, cells.length * pitch + lead * 2 - width);
    const offset = Math.min(maxOffset, Math.max(0, activeBeat * pitch));
    track.style.transform = `translate3d(${-offset}px,0,0)`;
  }, [activeBeat, reducedMotion, useBeatGrid, bpm, cells.length]);

  return (
    <div className="timeline-wrap">
      <div
        ref={viewportRef}
        className={`timeline${useBeatGrid ? " timeline--beats" : ""}`}
        role="group"
        aria-label="Chord timeline"
        tabIndex={0}
      >
        <div ref={trackRef} className="timeline-track">
          {useBeatGrid
            ? cells.map((cell) => (
                <button
                  key={cell.beat}
                  type="button"
                  className={[
                    "beat-cell",
                    !animated && cell.beat === activeBeat ? "is-active" : "",
                    cell.isBarStart ? "is-bar-start" : "",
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
                  aria-current={!animated && cell.beat === activeBeat ? "true" : undefined}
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
        </div>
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
