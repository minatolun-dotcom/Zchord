import { useState } from "react";
import { api } from "../api";
import type { SongMeta } from "../types";

interface Props {
  onUploaded: (meta: SongMeta) => void;
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "That file could not be read.";
}

export default function AudioDropzone({ onUploaded }: Props) {
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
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
    <div
      className={`upload-zone${dragging ? " is-dragging" : ""}${busy ? " is-busy" : ""}`}
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(event) => {
        event.preventDefault();
        setDragging(false);
      }}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        const file = event.dataTransfer.files?.[0];
        if (file && !busy) void accept(file);
      }}
    >
      <label className="upload-button" htmlFor="audio-file">
        <svg viewBox="0 0 24 24" aria-hidden="true" fill="none">
          <path
            d="M12 16V4m0 0L8 8m4-4 4 4M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        <span>{busy ? "Reading audio…" : "Upload audio file"}</span>
      </label>
      <input
        id="audio-file"
        className="sr-only"
        type="file"
        accept=".mp3,.wav,.m4a,.flac,.ogg,.webm"
        disabled={busy}
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) void accept(file);
        }}
      />
      {error && (
        <p className="error-note" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
