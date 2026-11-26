import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "../api";
import ChordTimeline from "../components/ChordTimeline";
import FretboardDiagram from "../components/FretboardDiagram";
import InstrumentSwitcher from "../components/InstrumentSwitcher";
import Player, { formatTime } from "../components/Player";
import StatusBadge from "../components/StatusBadge";
import type { ChordSegment, SongResponse } from "../types";
import { SiteHeader } from "./Landing";

/** Backoff for transient GET failures; three retries, then a terminal error. */
const RETRY_DELAYS_MS = [1000, 2000, 4000];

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
    <div className="app-shell">
      <SiteHeader />
      <main>{children}</main>
      <footer className="site-footer">
        <span>Local-first · acoustic guitar first</span>
        <span className="mono">E A D G B E</span>
      </footer>
    </div>
  );
}

function StatePage({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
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
              ? "Reading the chords and lining them up with the beat. This page updates on its own."
              : "Your song is in the queue. This page updates on its own."}
          </p>
          {status ? (
            <StatusBadge status={status} />
          ) : (
            <p className="pending-note mono">Looking for the song…</p>
          )}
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
    activeIndex =
      currentTime >= segments[segments.length - 1].end ? segments.length - 1 : 0;
  }
  const activeChord = segments[activeIndex]?.chord ?? "N";

  return (
    <SongShell>
      <div className="song-page">
        <header className="song-heading">
          <h1>{meta.title || "Untitled song"}</h1>
          <div className="song-heading-meta">
            <span className="mono">
              {meta.source === "youtube" ? "YouTube audio" : "Uploaded audio"}
              {duration && duration > 0 ? ` · ${formatTime(duration)}` : ""}
            </span>
            <StatusBadge status={status} />
          </div>
        </header>

        <Player songId={id} duration={duration} onTimeChange={setCurrentTime} />

        <div className="song-grid">
          <section className="song-panel song-panel--timeline" aria-label="Chord timeline">
            <h2>The chords</h2>
            <p className="panel-intro">
              Follow the blocks as the song plays. Click one to correct its chord.
            </p>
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

          <aside className="song-panel song-panel--fingering" aria-label="Fingering">
            <h2>At the playhead</h2>
            <p className="panel-intro">
              {activeChord === "N"
                ? "No chord at this moment."
                : `One way to hold ${activeChord}.`}
            </p>
            <FretboardDiagram chord={activeChord} />
            <InstrumentSwitcher />
          </aside>
        </div>
      </div>
    </SongShell>
  );
}
