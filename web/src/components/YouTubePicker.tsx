import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";
import { api } from "../api";
import type { SearchResult } from "../types";

interface Props {
  initialQuery: string;
  triggerRef: RefObject<HTMLButtonElement | null>;
  onSelect: (result: SearchResult) => void;
  onClose: () => void;
}

function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

function looksLikeLink(value: string): boolean {
  return /^(https?:\/\/|www\.|youtu\.be\/|youtube\.com\/)/i.test(value);
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Search is unavailable right now.";
}

export default function YouTubePicker({ initialQuery, triggerRef, onSelect, onClose }: Props) {
  const [query, setQuery] = useState(initialQuery);
  const [searched, setSearched] = useState(initialQuery);
  const [suggested, setSuggested] = useState(true);
  const [results, setResults] = useState<SearchResult[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const panelRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const requestId = useRef(0);
  const mounted = useRef(false);

  async function runSearch(term: string) {
    const q = term.trim() || "acoustic guitar";
    const id = ++requestId.current;
    setSearched(q);
    setState("loading");
    setError("");
    try {
      const found = await api.searchYoutube(q);
      // A slower earlier request must not overwrite a newer query's results.
      if (id !== requestId.current) return;
      setResults(found);
      setState("ready");
    } catch (cause) {
      if (id !== requestId.current) return;
      setResults([]);
      setError(messageOf(cause));
      setState("error");
    }
  }

  useEffect(() => {
    void runSearch(initialQuery);
    inputRef.current?.focus();
    // Run the labelled starter search once when the popup opens; invalidate it on close.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    return () => {
      requestId.current += 1;
    };
  }, [initialQuery]);

  useEffect(() => {
    if (!mounted.current) {
      mounted.current = true;
      return;
    }
    if (looksLikeLink(query.trim())) return;
    const timer = window.setTimeout(() => {
      setSuggested(false);
      void runSearch(query);
    }, 400);
    return () => window.clearTimeout(timer);
    // runSearch is stable enough here; the request id guards stale responses.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    function onPointerDown(event: MouseEvent) {
      const target = event.target as Node;
      if (panelRef.current?.contains(target) || triggerRef.current?.contains(target)) return;
      onClose();
    }
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, [onClose, triggerRef]);

  return (
    <div className="picker" ref={panelRef} role="dialog" aria-label="Find on YouTube">
      <form
        className="picker-head"
        onSubmit={(event) => {
          event.preventDefault();
          setSuggested(false);
          void runSearch(query);
        }}
      >
        <label className="sr-only" htmlFor="youtube-search">
          Search by song or artist
        </label>
        <input
          id="youtube-search"
          ref={inputRef}
          type="search"
          value={query}
          placeholder="Search by song or artist"
          onChange={(event) => setQuery(event.target.value)}
        />
        <button className="button-quiet button-small" type="submit">
          Search
        </button>
        <button className="picker-close" type="button" aria-label="Close search" onClick={onClose}>
          <svg viewBox="0 0 20 20" aria-hidden="true" fill="none">
            <path
              d="m5 5 10 10M15 5 5 15"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
            />
          </svg>
        </button>
      </form>

      <p className="picker-caption">
        {state === "loading" ? (
          "Searching YouTube…"
        ) : (
          <>
            {suggested ? "Suggested query: " : "Results for "}
            <span className="mono">{searched}</span>
          </>
        )}
      </p>

      {state === "error" && (
        <p className="error-note" role="alert">
          {error} <button type="button" className="text-button" onClick={() => void runSearch(query)}>Try again</button>
        </p>
      )}

      {state === "ready" && results.length === 0 && (
        <p className="empty-note">No matches yet. Try a song title or an artist name.</p>
      )}

      {results.length > 0 && (
        <ul className="result-list">
          {results.map((result, index) => (
            <li key={`${result.id}-${index}`}>
              <button className="result-row" type="button" onClick={() => onSelect(result)}>
                {result.thumbnail ? (
                  <img className="result-thumb" src={result.thumbnail} alt="" />
                ) : (
                  <span className="result-thumb result-thumb--empty" aria-hidden="true">
                    <svg viewBox="0 0 32 32" fill="none">
                      <path
                        d="M12 10.5v11l9-5.5-9-5.5ZM6 6h20a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Z"
                        stroke="currentColor"
                        strokeWidth="1.5"
                        strokeLinejoin="round"
                      />
                    </svg>
                  </span>
                )}
                <span className="result-copy">
                  <span className="result-title">{result.title}</span>
                  <span className="result-channel">{result.channel}</span>
                </span>
                <span className="result-duration mono">{formatDuration(result.duration)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <p className="rights-notice rights-notice--small">
        Only use audio you are authorized to analyze. Prefer the original upload when you have it.
      </p>
    </div>
  );
}
