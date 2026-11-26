import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "../api";
import { transposeChord } from "../chords";
import ChordTimeline from "../components/ChordTimeline";
import FretboardDiagram from "../components/FretboardDiagram";
import InstrumentSwitcher from "../components/InstrumentSwitcher";
import LoadingBeat from "../components/LoadingBeat";
import Player, { formatTime } from "../components/Player";
import StatusBadge from "../components/StatusBadge";
import Waveform from "../components/Waveform";
import type { ChordSegment, SongResponse } from "../types";
import { SiteHeader } from "./Landing";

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

function nearbyChords(segments: ChordSegment[], activeIndex: number): string[] {
  if (!segments.length) return [];
  const chords: string[] = [];
  for (const index of [activeIndex - 1, activeIndex, activeIndex + 1]) {
    if (index < 0 || index >= segments.length) continue;
    const chord = segments[index].chord;
    if (chords[chords.length - 1] !== chord) chords.push(chord);
  }
  return chords.slice(0, 3);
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
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [correctionError, setCorrectionError] = useState<string | null>(null);
  const [view, setView] = useState<View>("wave");
  const [transpose, setTranspose] = useState(0);
  const [capo, setCapo] = useState(0);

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
  const displaySegments = useMemo(
    () => segments.map((segment) => ({
      ...segment,
      chord: transposeChord(segment.chord, transpose + capo),
    })),
    [segments, transpose, capo],
  );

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
          <h1>Preparing your song</h1>
          <p>
            {status === "processing"
              ? "Reading the chords and lining them up with the beat."
              : "Your song is in the queue. This page updates on its own."}
          </p>
          <LoadingBeat />
          {status ? <StatusBadge status={status} /> : <p className="pending-note mono">Looking for the song…</p>}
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
  const displayChord = displaySegments[activeIndex]?.chord ?? "N";
  const shapeChord = transposeChord(displayChord, -capo);
  const diagrams = nearbyChords(displaySegments, activeIndex);

  return (
    <SongShell>
      <div className="song-page song-page--console">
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

        <div className="key-controls" aria-label="Key and capo">
          <div className="key-group">
            <span className="key-label">Key</span>
            <button type="button" aria-label="Transpose down" onClick={() => setTranspose((value) => Math.max(-12, value - 1))}>−</button>
            <strong className="mono">{transpose > 0 ? `+${transpose}` : transpose}</strong>
            <button type="button" aria-label="Transpose up" onClick={() => setTranspose((value) => Math.min(12, value + 1))}>+</button>
          </div>
          <div className="key-group">
            <span className="key-label">Capo</span>
            <button type="button" aria-label="Capo down" onClick={() => setCapo((value) => Math.max(0, value - 1))}>−</button>
            <strong className="mono">{capo}</strong>
            <button type="button" aria-label="Capo up" onClick={() => setCapo((value) => Math.min(12, value + 1))}>+</button>
          </div>
        </div>

        <div className="song-stage" key={view}>
          {view === "wave" && (
            <>
              <Waveform songId={id} duration={duration} currentTime={currentTime} />
              <div className="stage-caption mono">
                <span>{formatTime(currentTime)}</span>
                <span>{displayChord === "N" ? "no chord" : displayChord}</span>
              </div>
            </>
          )}
          {view === "grid" && (
            <div className="chord-grid" role="group" aria-label="Chord grid">
              {displaySegments.map((segment, index) => (
                <button
                  key={`${segment.start}-${index}`}
                  type="button"
                  className={`grid-cell${index === activeIndex ? " is-active" : ""}`}
                  onClick={() => setEditingIndex(index)}
                >
                  <strong>{segment.chord}</strong>
                </button>
              ))}
            </div>
          )}
          {view === "diagrams" && (
            <div className="diagram-focus">
              <FretboardDiagram chord={shapeChord} />
              <span className="mono">{displayChord === "N" ? "No chord" : `${displayChord} · ${formatTime(currentTime)}`}</span>
            </div>
          )}
        </div>

        <Player songId={id} duration={duration} onTimeChange={setCurrentTime} />

        <section className="chord-rail" aria-label="Chord timeline">
          {displaySegments.length ? (
            <ChordTimeline
              segments={displaySegments}
              currentTime={currentTime}
              activeIndex={activeIndex}
              bpm={bpm}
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

        <section className="diagram-strip" aria-label="Nearby chord fingerings">
          {diagrams.map((chord, index) => {
            const shape = transposeChord(chord, -capo);
            return (
              <div className={`diagram-card${chord === displayChord ? " is-active" : ""}`} key={`${chord}-${index}`}>
                <span className="diagram-label mono">{chord}</span>
                <FretboardDiagram chord={shape} showCaption={chord === displayChord} />
              </div>
            );
          })}
          <InstrumentSwitcher />
        </section>
      </div>
    </SongShell>
  );
}
