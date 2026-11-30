import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import AudioDropzone from "../components/AudioDropzone";
import YouTubePicker from "../components/YouTubePicker";
import type { SearchResult, SongMeta } from "../types";

const STARTER_QUERY = "acoustic guitar";
const LIVE_SEARCH_DELAY_MS = 400;

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "That link could not be analyzed.";
}

function looksLikeLink(value: string): boolean {
  return /^(https?:\/\/|www\.|youtu\.be\/|youtube\.com\/)/i.test(value);
}

export default function Landing() {
  const navigate = useNavigate();
  const triggerRef = useRef<HTMLButtonElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [pickerQuery, setPickerQuery] = useState(STARTER_QUERY);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const value = query.trim();
    if (!value || looksLikeLink(value) || pending) return;
    const timer = window.setTimeout(() => {
      setPickerQuery(value);
      setPickerOpen(true);
    }, LIVE_SEARCH_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [query, pending]);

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

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = query.trim();
    if (!value) {
      searchRef.current?.focus();
      return;
    }
    if (looksLikeLink(value)) {
      void analyze(value);
      return;
    }
    setPickerQuery(value);
    setPickerOpen(true);
  }

  function selectResult(result: SearchResult) {
    setPickerOpen(false);
    void analyze(result.url);
  }

  return (
    <div className="app-shell app-shell--landing">
      <main className="landing-main">
        <div className="landing-console">
          <h1 className="landing-title">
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
          </h1>

          <div className="youtube-controls">
            <form className="landing-search" onSubmit={submitSearch} role="search">
              <label className="sr-only" htmlFor="song-search">Song name or YouTube link</label>
              <input
                ref={searchRef}
                id="song-search"
                type="text"
                inputMode="url"
                autoComplete="off"
                placeholder="Search a song or paste a YouTube link"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
              <AudioDropzone onUploaded={openSong} />
              <button
                ref={triggerRef}
                className="icon-button icon-button--primary"
                type="submit"
                disabled={pending}
                aria-label="Find on YouTube"
              >
                <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
                  <circle cx="11" cy="11" r="6.5" />
                  <path d="m16 16 4 4" />
                </svg>
              </button>
            </form>

            {pickerOpen && (
              <YouTubePicker
                initialQuery={pickerQuery}
                triggerRef={triggerRef}
                onSelect={selectResult}
                onClose={() => setPickerOpen(false)}
              />
            )}
          </div>

          {error && <p className="error-note" role="alert">{error}</p>}
          <p className="rights-notice rights-notice--small">
            Only analyze audio you have the rights to use. You can also{" "}
            <a href="./local.html">analyse in your browser</a> with no server.
          </p>
        </div>
      </main>
    </div>
  );
}
