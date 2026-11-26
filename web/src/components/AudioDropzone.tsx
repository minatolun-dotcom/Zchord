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
  const [fileName, setFileName] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function accept(file: File) {
    setFileName(file.name);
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
      className={`dropzone${dragging ? " is-dragging" : ""}${busy ? " is-busy" : ""}`}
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
      <label className="dropzone-label" htmlFor="audio-file">
        <svg className="dropzone-icon" viewBox="0 0 32 32" aria-hidden="true" fill="none">
          <path
            d="M16 21V5m0 0-5 5m5-5 5 5M5 22v3a2 2 0 0 0 2 2h18a2 2 0 0 0 2-2v-3"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        <span className="dropzone-action">
          {busy ? "Reading your file…" : "Choose an audio file"}
        </span>
        <span className="dropzone-hint">or drop it here · mp3, wav, m4a, ogg, flac</span>
      </label>
      <input
        id="audio-file"
        className="sr-only"
        type="file"
        accept=".mp3,.wav,.m4a,.aac,.ogg,.flac,audio/*"
        disabled={busy}
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) void accept(file);
        }}
      />
      {fileName && <p className="file-note mono">{fileName}</p>}
      {error && (
        <p className="error-note" role="alert">
          {error} Try another file.
        </p>
      )}
    </div>
  );
}
