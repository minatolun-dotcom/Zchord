import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import AudioDropzone from "../components/AudioDropzone";
import YouTubePicker from "../components/YouTubePicker";
import type { SearchResult, SongMeta } from "../types";

const STARTER_QUERY = "acoustic guitar";

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "That link could not be analyzed.";
}

export function SiteHeader() {
  return (
    <header className="site-header">
      <Link className="brand" to="/">
        <svg className="brand-mark" viewBox="0 0 28 28" aria-hidden="true" fill="none">
          <path
            d="M6 4v20M11 4v20M16 4v20M21 4v20M4 9h20M4 16h20"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
          <circle cx="11" cy="9" r="2.2" fill="currentColor" />
          <circle cx="21" cy="16" r="2.2" fill="currentColor" />
        </svg>
        zchord
      </Link>
      <span className="header-note">Runs here, on your machine</span>
    </header>
  );
}

function ChordSpecimen() {
  const stringY = (index: number) => 20 + index * 24;
  const fretX = (fret: number) => 44 + (fret - 0.5) * 48;
  const fretted = [
    { string: 0, fret: 3 },
    { string: 1, fret: 2 },
    { string: 5, fret: 3 },
  ];

  return (
    <figure className="specimen">
      <svg
        className="fretboard"
        viewBox="0 0 248 160"
        role="img"
        aria-label="G major fingering: low E string at the third fret, A at the second, high E at the third"
      >
        <circle cx={fretX(3)} cy={104} r="3" className="fret-inlay" />
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <line
            key={`string-${i}`}
            x1="12"
            x2="236"
            y1={stringY(i)}
            y2={stringY(i)}
            className="fret-string"
            strokeWidth={1.6 - i * 0.16}
          />
        ))}
        {[0, 1, 2, 3, 4].map((fret) => (
          <line
            key={`fret-${fret}`}
            x1={44 + fret * 48}
            x2={44 + fret * 48}
            y1="20"
            y2="140"
            className={fret === 0 ? "fret-nut" : "fret-wire"}
          />
        ))}
        {[2, 3, 4].map((i) => (
          <circle key={`open-${i}`} cx="28" cy={stringY(i)} r="4" className="fret-open" />
        ))}
        {fretted.map(({ string, fret }) => (
          <circle
            key={`dot-${string}`}
            cx={fretX(fret)}
            cy={stringY(string)}
            r="7"
            className="fret-dot"
          />
        ))}
      </svg>
      <figcaption className="specimen-caption">
        <span className="specimen-chord mono">G</span>
        <span className="specimen-frets mono">3 2 0 0 0 3</span>
      </figcaption>
    </figure>
  );
}

export default function Landing() {
  const navigate = useNavigate();
  const triggerRef = useRef<HTMLButtonElement>(null);
  const [link, setLink] = useState("");
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function openSong(meta: SongMeta) {
    navigate(`/song/${meta.id}`);
  }

  async function analyze(url: string) {
    setPending(true);
    setError(null);
    try {
      openSong(await api.analyzeYoutube(url));
    } catch (cause) {
      setError(messageOf(cause));
    } finally {
      setPending(false);
    }
  }

  function submitLink(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const url = link.trim();
    if (!url) {
      setError("Paste a YouTube link first, or use Find on YouTube.");
      return;
    }
    void analyze(url);
  }

  function selectResult(result: SearchResult) {
    setPickerOpen(false);
    void analyze(result.url);
  }

  return (
    <div className="app-shell">
      <SiteHeader />

      <main>
        <section className="hero">
          <div className="hero-copy">
            <h1>
              Know the chords.
              <span>Play the song.</span>
            </h1>
            <div className="hero-rule" aria-hidden="true" />
            <p>
              Drop in a recording or find it on YouTube. Zchord works out the chord timeline and
              shows you how to hold each one — right here, without sending your audio away.
            </p>
          </div>
          <ChordSpecimen />
        </section>

        <section className="workbench" aria-label="Choose a song source">
          <div className="source-card source-card--file">
            <h2>Start with your audio</h2>
            <p className="intro">
              A song you already have gives the clearest result. Pick a file from this machine or
              drag it onto the bench.
            </p>
            <AudioDropzone onUploaded={openSong} />
          </div>

          <div className="source-card source-card--youtube">
            <h2>Or use a YouTube link</h2>
            <p className="intro">Paste a link you are authorized to use, or search by song name.</p>

            <div className="youtube-controls">
              <form className="link-form" onSubmit={submitLink}>
                <label className="sr-only" htmlFor="youtube-link">
                  YouTube link
                </label>
                <input
                  id="youtube-link"
                  type="url"
                  inputMode="url"
                  placeholder="Paste a YouTube link"
                  value={link}
                  onChange={(event) => setLink(event.target.value)}
                />
                <button className="button-primary" type="submit" disabled={pending}>
                  Analyze link
                </button>
              </form>
              <button
                ref={triggerRef}
                className="button-quiet"
                type="button"
                aria-expanded={pickerOpen}
                aria-haspopup="dialog"
                onClick={() => setPickerOpen((open) => !open)}
              >
                Find on YouTube
              </button>
              {pending && <p className="pending-note mono">Starting analysis…</p>}
              {error && (
                <p className="error-note" role="alert">
                  {error}
                </p>
              )}
            </div>

            <p className="rights-notice">
              Only analyze audio you have the rights to use. Keep the original recording when you
              can — it is faster and more accurate.
            </p>

            {pickerOpen && (
              <YouTubePicker
                initialQuery={STARTER_QUERY}
                triggerRef={triggerRef}
                onSelect={selectResult}
                onClose={() => setPickerOpen(false)}
              />
            )}
          </div>
        </section>
      </main>

      <footer className="site-footer">
        <span>Local-first · acoustic guitar first</span>
        <span className="mono">E A D G B E</span>
      </footer>
    </div>
  );
}
