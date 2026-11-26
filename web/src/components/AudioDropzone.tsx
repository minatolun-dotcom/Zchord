import { useRef, useState } from "react";
import { api } from "../api";
import type { SongMeta } from "../types";

interface Props {
  onUploaded: (meta: SongMeta) => void;
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "That file could not be read.";
}

/** An icon-only upload control, meant to sit beside the search button. */
export default function AudioDropzone({ onUploaded }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function accept(file: File) {
    setError(null);
    setBusy(true);
    try {
      onUploaded(await api.uploadFile(file));
    } catch (cause) {
      setError(messageOf(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button
        className="icon-button"
        type="button"
        aria-label="Upload audio file"
        disabled={busy}
        onClick={() => inputRef.current?.click()}
        onDragOver={(event) => event.preventDefault()}
        onDrop={(event) => {
          event.preventDefault();
          const file = event.dataTransfer.files?.[0];
          if (file && !busy) void accept(file);
        }}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 16V4m0 0L8 8m4-4 4 4M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" />
        </svg>
      </button>
      <input
        ref={inputRef}
        className="sr-only"
        type="file"
        accept=".mp3,.wav,.m4a,.flac,.ogg,.webm"
        disabled={busy}
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) void accept(file);
        }}
      />
      {error && <p className="error-note" role="alert">{error}</p>}
    </>
  );
}
