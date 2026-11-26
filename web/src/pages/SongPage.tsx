import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "../api";
import ChordTimeline from "../components/ChordTimeline";
import FretboardDiagram from "../components/FretboardDiagram";
import InstrumentSwitcher from "../components/InstrumentSwitcher";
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
    const next = segments.map((segment, position) =>
      position === index ? { ...segment, chord, confidence: 1 } : segment,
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
          <p className="error-note" role="alert">
            {loadError}
          </p>
        </StatePage>
      </SongShell>
    );
  }

  const meta = song?.meta;
  const status = meta?.status;
  const duration =
    meta?.duration ?? (segments.length ? segments[segments.length - 1].end : null);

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
          {status ? <StatusBadge status={status} /> : <p className="pending-note mono">Looking for the song…</p>}
        </div>
      </SongShell>
    );
  }

  if (status === "failed") {
    return (
      <SongShell>
        <StatePage title="Analysis didn't finish">
          <p className="error-note" role="alert">
            {meta.error || "The audio could not be analyzed."}
          </p>
        </StatePage>
      </SongShell>
    );
  }

  let activeIndex = segments.findIndex(
    (segment) => currentTime >= segment.start && currentTime < segment.end,
  );
  if (activeIndex < 0 && segments.length) {
    activeIndex = currentTime >= segments[segments.length - 1].end ? segments.length - 1 : 0;
  }
  const activeChord = segments[activeIndex]?.chord ?? "N";
  const diagrams = nearbyChords(segments, activeIndex);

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

        <div className="song-stage" key={view}>
          {view === "wave" && (
            <>
              <Waveform songId={id} duration={duration} currentTime={currentTime} />
              <div className="stage-caption mono">
                <span>{formatTime(currentTime)}</span>
                <span>{activeChord === "N" ? "no chord" : activeChord}</span>
              </div>
            </>
          )}
          {view === "grid" && (
            <div className="chord-grid" role="group" aria-label="Chord grid">
              {segments.map((segment, index) => (
                <button
                  key={`${segment.start}-${index}`}
                  type="button"
                  className={`grid-cell${index === activeIndex ? " is-active" : ""}`}
                  onClick={() => setEditingIndex(index)}
                >
                  <strong>{segment.chord}</strong>
                  <span className="mono">{formatTime(segment.start)}</span>
                </button>
              ))}
            </div>
          )}
          {view === "diagrams" && (
            <div className="diagram-focus">
              <FretboardDiagram chord={activeChord} />
              <span className="mono">{activeChord === "N" ? "No chord" : `${activeChord} · ${formatTime(currentTime)}`}</span>
            </div>
          )}
        </div>

        <section className="chord-rail" aria-label="Chord timeline">
          {segments.length ? (
            <ChordTimeline
              segments={segments}
              currentTime={currentTime}
              activeIndex={activeIndex}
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
          {diagrams.map((chord, index) => (
            <div className={`diagram-card${chord === activeChord ? " is-active" : ""}`} key={`${chord}-${index}`}>
              <span className="diagram-label mono">{chord}</span>
              <FretboardDiagram chord={chord} showCaption={chord === activeChord} />
            </div>
          ))}
          <InstrumentSwitcher />
        </section>

        <Player songId={id} duration={duration} onTimeChange={setCurrentTime} />
      </div>
    </SongShell>
  );
}
