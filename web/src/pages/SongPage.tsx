import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "../api";
import { transposeChord } from "../chords";
import { simplifySegments } from "../chordSimplification";
import { simplifySymbol } from "../simplify";
import AnalysisProgress from "../components/AnalysisProgress";
import ChordComplexity, { mapComplexityToMode } from "../components/ChordComplexity";
import type { ChordComplexity as ChordComplexityValue } from "../components/ChordComplexity";
import ChordTimeline from "../components/ChordTimeline";
import FretboardDiagram from "../components/FretboardDiagram";
import InstrumentSwitcher from "../components/InstrumentSwitcher";
import KeyBadge from "../components/KeyBadge";
import LoadingBeat, { MusicQuote } from "../components/LoadingBeat";
import {
  advancedChordFlags,
  keyAt,
} from "../components/ModeSwitch";
import Player, { formatTime } from "../components/Player";
import SiteHeader from "../components/SiteHeader";
import StatusBadge from "../components/StatusBadge";
import TransposeControl from "../components/TransposeControl";
import Waveform from "../components/Waveform";
import { romanFor, METER_CONFIDENCE_THRESHOLD } from "../romanNumerals";
import MatchStrength from "../components/MatchStrength";
import type { ChordSegment, DisplayMode, DisplaySegment, SongResponse } from "../types";

/** Backoff for transient GET failures; three retries, then a terminal error. */
const RETRY_DELAYS_MS = [1000, 2000, 4000];
type View = "wave" | "grid" | "diagrams";
const VIEWS: { id: View; label: string }[] = [
  { id: "wave", label: "Wave" },
  { id: "grid", label: "Grid" },
  { id: "diagrams", label: "Chords" },
];

function messageOf(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function isNotFound(error: unknown): boolean {
  if (error && typeof error === "object" && "status" in error) {
    if ((error as { status?: unknown }).status === 404) return true;
  }
  return error instanceof Error && /not found/i.test(error.message);
}

function SongShell({ children }: { children: ReactNode }) {
  return (
    <div className="app-shell app-shell--song">
      <SiteHeader />
      <main>{children}</main>
    </div>
  );
}

function StatePage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="loading-page">
      <h1>{title}</h1>
      {children}
      <p>
        <Link to="/">Back to start</Link>
      </p>
    </div>
  );
}

export default function SongPage() {
  const routeId = useParams<{ id: string }>().id;
  const pathname = useLocation().pathname;
  const id = routeId ?? pathname.split("/").filter(Boolean).pop() ?? "";

  const [song, setSong] = useState<SongResponse | null>(null);
  const [missing, setMissing] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [segments, setSegments] = useState<ChordSegment[]>([]);
  const [currentTime, setCurrentTime] = useState(0);
  const [transposeTab, setTransposeTab] = useState<"chord" | "capo">("chord");
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [correctionError, setCorrectionError] = useState<string | null>(null);
  const [view, setView] = useState<View>("grid");
  const [complexity, setComplexity] = useState<ChordComplexityValue>("basic");
  const mode: DisplayMode = mapComplexityToMode(complexity);
  const [transpose, setTranspose] = useState(0);
  const [capo, setCapo] = useState(0);
  const [romanNumerals, setRomanNumerals] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    if (!id) {
      setMissing(true);
      return;
    }
    let active = true;
    let timer: number | undefined;
    let retries = 0;

    async function poll() {
      try {
        const data = await api.getSong(id);
        if (!active) return;
        retries = 0;
        setSong(data);
        setSegments(data.analysis?.segments ?? []);
        setMissing(false);
        setLoadError(null);
        setEditingIndex(null);
        setCorrectionError(null);
        if (data.meta.status === "ready" || data.meta.status === "failed") return;
      } catch (error) {
        if (!active) return;
        if (isNotFound(error)) {
          setSong(null);
          setSegments([]);
          setMissing(true);
          return;
        }
        if (retries < RETRY_DELAYS_MS.length) {
          timer = window.setTimeout(() => void poll(), RETRY_DELAYS_MS[retries]);
          retries += 1;
          return;
        }
        setSong(null);
        setSegments([]);
        setLoadError(messageOf(error, "The song could not be loaded."));
        return;
      }
      if (active) timer = window.setTimeout(() => void poll(), 1000);
    }

    void poll();
    return () => {
      active = false;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [id]);

  async function chooseChord(chord: string) {
    if (editingIndex === null) return;
    const index = editingIndex;
    const baseChord = transposeChord(chord, -(transpose + capo));
    const next = segments.map((segment, position) =>
      position === index ? { ...segment, chord: baseChord, confidence: 1 } : segment,
    );
    setSaving(true);
    setCorrectionError(null);
    try {
      const saved = await api.saveSegments(id, next);
      const corrected = saved?.segments ?? next;
      setSegments(corrected);
      setSong((previous) =>
        previous?.analysis
          ? { ...previous, analysis: { ...previous.analysis, segments: corrected } }
          : previous,
      );
      setEditingIndex(null);
    } catch (error) {
      setCorrectionError(messageOf(error, "That chord could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  const bpm = song?.analysis?.bpm ?? null;
  const regions = song?.analysis?.key_regions;
  const detectedMeter = song?.analysis?.meter ?? null;
  const meter =
    detectedMeter && detectedMeter.confidence >= METER_CONFIDENCE_THRESHOLD ? detectedMeter : null;
  // One stored analysis, many views: simplification never re-runs recognition.
  const displaySegments = useMemo<DisplaySegment[]>(() => {
    const offset = transpose + capo;
    const simplified = simplifySegments(segments, mode, {
      strengths: song?.analysis?.match_strength ?? null,
      keyRegions: regions,
      bpm,
    });
    let previousKey: string | null = null;
    return simplified.map((item, index) => {
      const raw = segments[index];
      const flags = advancedChordFlags(raw, regions, previousKey, offset);
      previousKey = keyAt(raw.start, regions);
      return {
        ...item,
        // Avoid a zero-semitone transpose: it would respell flats as sharps.
        chord: offset ? transposeChord(item.chord, offset) : item.chord,
        inversion: mode === "advanced" ? flags.inversion : null,
        borrowed: mode === "advanced" && flags.borrowed,
        keyChange: mode === "advanced" && flags.keyChange,
      };
    });
  }, [segments, regions, bpm, song?.analysis?.match_strength, mode, transpose, capo]);

  // Roman numerals label views only; the timeline keeps editable chord symbols.
  const detectedKey = song?.analysis?.key ?? null;
  // Transpose/capo change the displayed symbol but not the detected key, so
  // undo that offset before naming the degree of the stored chord.
  const romanLabel = (displayedChord: string): string =>
    romanFor(transposeChord(displayedChord, -(transpose + capo)), detectedKey);

  const beatSeconds = bpm && bpm > 0 ? 60 / bpm : 0.5;
  const beatsPerBar = Number(meter?.signature?.split("/")[0]) || 4;
  const activeBar = Math.floor(currentTime / beatSeconds / beatsPerBar);
  const bars = useMemo(() => {
    const lastEnd = displaySegments.at(-1)?.end ?? 0;
    const totalBars = Math.max(1, Math.ceil(lastEnd / beatSeconds / beatsPerBar));
    const activeBar = Math.floor(currentTime / beatSeconds / beatsPerBar);
    const from = Math.max(0, Math.min(activeBar - 3, totalBars - 32));
    const visible = Array.from({ length: Math.min(32, totalBars - from) }, (_, offset) => {
      const index = from + offset;
      const cells = Array.from({ length: beatsPerBar }, (_, beat) => {
        const time = (index * beatsPerBar + beat) * beatSeconds;
        const segment = displaySegments.find((item) => time >= item.start && time < item.end);
        return { time, chord: segment?.chord ?? "—" };
      });
      return { index, cells };
    });
    return visible;
  }, [displaySegments, beatSeconds, beatsPerBar, activeBar]);

  if (missing) {
    return (
      <SongShell>
        <StatePage title="Song not found">
          <p>This song is not on this machine. Start with a file or a YouTube link.</p>
        </StatePage>
      </SongShell>
    );
  }

  if (loadError) {
    return (
      <SongShell>
        <StatePage title="The song could not be opened">
          <p className="error-note" role="alert">{loadError}</p>
        </StatePage>
      </SongShell>
    );
  }

  const meta = song?.meta;
  const status = meta?.status;
  const duration = meta?.duration ?? (segments.length ? segments[segments.length - 1].end : null);

  if (!song || !status || status === "queued" || status === "processing") {
    return (
      <SongShell>
        <div className="loading-page">
          <AnalysisProgress progress={meta?.progress} stage={meta?.progress_stage} />
          <LoadingBeat />
          {status ? <StatusBadge status={status} /> : <p className="pending-note mono">Looking for the song…</p>}
          <MusicQuote />
        </div>
      </SongShell>
    );
  }

  if (status === "failed") {
    return (
      <SongShell>
        <StatePage title="Analysis didn't finish">
          <p className="error-note" role="alert">{meta.error || "The audio could not be analyzed."}</p>
        </StatePage>
      </SongShell>
    );
  }

  let activeIndex = displaySegments.findIndex(
    (segment) => currentTime >= segment.start && currentTime < segment.end,
  );
  if (activeIndex < 0 && displaySegments.length) {
    activeIndex =
      currentTime >= displaySegments[displaySegments.length - 1].end
        ? displaySegments.length - 1
        : 0;
  }
  const activeSegment = displaySegments[activeIndex];
  const displayChord = activeSegment?.chord ?? "N";
  const analysis = song?.analysis;
  const baseKey = segments.find((segment) => segment.chord !== "N")?.chord ?? "C";
  const keyBase = simplifySymbol(analysis?.key ?? baseKey);
  const pitchOffset = transpose + capo;
  const keyLabel = pitchOffset ? simplifySymbol(transposeChord(keyBase, pitchOffset)) : keyBase;
  const trio = [
    displaySegments[activeIndex - 1]?.chord ?? "—",
    displayChord,
    displaySegments[activeIndex + 1]?.chord ?? "—",
  ];

  return (
    <SongShell>
      <div className="song-page song-page--console" role="group" aria-label="Chord console">
        <header className="song-topbar">
          <Link className="back-button" to="/" aria-label="Back to start">
            <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="m14 6-6 6 6 6" />
            </svg>
          </Link>
          <div className="song-identity">
            <h1>{meta.title || "Untitled song"}</h1>
            <span className="mono">
              {meta.source === "youtube" ? "YouTube audio" : "Uploaded audio"}
              {duration && duration > 0 ? ` · ${formatTime(duration)}` : ""}
              {bpm ? ` · ${Math.round(bpm)} BPM` : ""}
              {meter?.signature?.trim() ? ` · ${meter.signature}` : ""}
            </span>
          </div>
          <div className="view-switch" role="tablist" aria-label="Chord view">
            {VIEWS.map((item) => (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={view === item.id}
                className={view === item.id ? "is-active" : ""}
                onClick={() => setView(item.id)}
              >
                {item.label}
              </button>
            ))}
          </div>
        </header>

        <div className="status-chips" aria-label="Song status">
          <span className="status-chip mono">{keyLabel}</span>
          {meter?.signature && <span className="status-chip mono">{meter.signature}</span>}
          {bpm && <span className="status-chip mono">{Math.round(bpm)} BPM</span>}
          <span className="status-chip mono">Capo {capo}</span>
        </div>

        <div className="key-controls" aria-label="Transpose, capo and detected key">
          <TransposeControl
            tab={transposeTab}
            chordShift={transpose}
            capoShift={capo}
            keyLabel={keyLabel}
            onTabChange={setTransposeTab}
            onChordShiftChange={setTranspose}
            onCapoShiftChange={setCapo}
          />
          <KeyBadge keyName={analysis?.key} meter={meter} />
        </div>

        <div className="detail-controls">
          <button
            className="text-button"
            type="button"
            aria-pressed={romanNumerals}
            onClick={() => setRomanNumerals((value) => !value)}
          >
            Roman
          </button>
          <div className="analysis-strip" aria-label="Chord analysis detail">
            <MatchStrength value={analysis?.match_strength?.[activeIndex]} />
            {activeSegment?.simplified && (
              <span className="analysis-flag">Simplified for {complexity}</span>
            )}
            {activeSegment?.inversion && (
              <span className="analysis-flag">Inversion {activeSegment.inversion}</span>
            )}
            {activeSegment?.borrowed && (
              <span className="analysis-flag">Borrowed chord</span>
            )}
            {activeSegment?.keyChange && (
              <span className="analysis-flag">Key change</span>
            )}
          </div>
        </div>

        <div className="song-stage" key={view}>
          {view === "wave" && (
            <>
              <Waveform songId={id} duration={duration} currentTime={currentTime} />
              <div className="stage-caption mono">
                <span>{formatTime(currentTime)}</span>
                <span>{displayChord === "N" ? "no chord" : romanNumerals ? romanLabel(displayChord) : displayChord}</span>
              </div>
            </>
          )}
          {view === "grid" && (
            <div className="chord-grid" role="group" aria-label="Chord grid">
              {bars.map((bar) => (
                <div className="bar-row" key={bar.index}>
                  <span className="bar-number mono">{bar.index}</span>
                  {bar.cells.map((cell) => {
                    const editIndex = displaySegments.findIndex(
                      (segment) => cell.time >= segment.start && cell.time < segment.end,
                    );
                    return (
                      <button
                        key={cell.time}
                        type="button"
                        className={`bar-cell grid-cell${currentTime >= cell.time && currentTime < cell.time + beatSeconds ? " is-active" : ""}${bar.index === activeBar + 1 ? " is-next-bar" : ""}`}
                        aria-current={
                          currentTime >= cell.time && currentTime < cell.time + beatSeconds
                            ? "step"
                            : undefined
                        }
                        onClick={() => editIndex >= 0 && setEditingIndex(editIndex)}
                      >
                        <strong>{romanNumerals && cell.chord !== "—" ? romanLabel(cell.chord) : cell.chord}</strong>
                      </button>
                    );
                  })}
                </div>
              ))}
            </div>
          )}
          {view === "diagrams" && (
            <div className="chord-trio">
              {trio.map((chord, index) => (
                <div className={`trio-slot${index === 1 ? " is-active" : ""}`} key={`${chord}-${index}`}>
                  <span className="diagram-label mono">{romanNumerals ? romanLabel(chord) : chord}</span>
                  {chord === "—" || chord === "N" ? (
                    <span className="trio-empty">—</span>
                  ) : (
                    <FretboardDiagram chord={transposeChord(chord, -capo)} showCaption={false} />
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="console-bottom">
          <div className="console-practice">
            <ChordComplexity value={complexity} onChange={setComplexity} />
            <div className="console-voicing">
              {displayChord === "N" ? (
                <span className="empty-note">No fingering</span>
              ) : (
                <FretboardDiagram
                  chord={displaySegments[activeIndex]?.chord ?? "C"}
                  showCaption={false}
                />
              )}
            </div>
          </div>
          <div className="instrument-bar">
            <InstrumentSwitcher />
          </div>
          <Player songId={id} duration={duration} onTimeChange={setCurrentTime} audioRef={audioRef} />

          <section className="chord-rail" aria-label="Chord timeline">
          {displaySegments.length ? (
            <ChordTimeline
              audioRef={audioRef}
              songId={id}
              segments={displaySegments}
              currentTime={currentTime}
              activeIndex={activeIndex}
              bpm={bpm}
              meter={meter}
              editingIndex={editingIndex}
              saving={saving}
              error={correctionError}
              onEdit={setEditingIndex}
              onCancel={() => setEditingIndex(null)}
              onChoose={(chord) => void chooseChord(chord)}
            />
          ) : (
            <p className="empty-note">No chords were detected for this recording.</p>
          )}
          </section>
        </div>
      </div>
    </SongShell>
  );
}
