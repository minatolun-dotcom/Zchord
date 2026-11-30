import { useRef, useState } from "react";
import { transposeChord } from "../chords";
import AnalysisProgress from "../components/AnalysisProgress";
import ChordTimeline from "../components/ChordTimeline";
import FretboardDiagram from "../components/FretboardDiagram";
import Player from "../components/Player";
import Waveform from "../components/Waveform";
import type { ChordSegment, DisplaySegment, MeterInfo } from "../types";
import { assetBaseUrl } from "./features";
import { saveLocalCorrection, saveLocalSong } from "./storage";
import { localVoicing } from "./voicing";

type Result = {
  segments: ChordSegment[];
  beats: number[];
  bpm: number | null;
  key: string | null;
  meter: string | null;
};

const id = "browser-local";

function recordingMimeType(): string | undefined {
  for (const type of ["audio/webm", "audio/mp4", "audio/ogg"]) {
    if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(type)) return type;
  }
  return undefined;
}

export default function LocalPage() {
  const [status, setStatus] = useState<"idle" | "processing" | "ready">("idle");
  const [stage, setStage] = useState<string | null>(null);
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [duration, setDuration] = useState<number | null>(null);
  const [peaks, setPeaks] = useState<number[]>([]);
  const [currentTime, setCurrentTime] = useState(0);
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [transpose, setTranspose] = useState(0);
  const [capo, setCapo] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const audioUrlRef = useRef<string | null>(null);

  async function analyseBlob(blob: Blob) {
    setError(null);
    setStatus("processing");
    setStage("Reading audio");
    setProgress(0.1);
    try {
      const buffer = await blob.arrayBuffer();
      // Decode in the main thread so the worker receives plain PCM at 16 kHz.
      const context = new AudioContext({ sampleRate: 16000 });
      const decoded = await context.decodeAudioData(buffer.slice(0));
      const mono = decoded.getChannelData(0).slice();
      const worker = new Worker(new URL("./analysis.worker.ts", import.meta.url), { type: "module" });
      worker.onmessage = (event: MessageEvent) => {
        const message = event.data as { type: string } & Record<string, unknown>;
        if (message.type === "progress") {
          setStage(String(message.step));
          setProgress(Number(message.value));
        } else if (message.type === "result") {
          const data = message as unknown as Result;
          setResult(data);
          setStatus("ready");
          setProgress(1);
          void saveLocalSong({ id, title: "Browser analysis", segments: data.segments, createdAt: Date.now() });
          worker.terminate();
        } else if (message.type === "error") {
          setError(String(message.message));
          setStatus("idle");
          worker.terminate();
        }
      };
      worker.postMessage(
        { type: "analyse", audio: mono, sampleRate: decoded.sampleRate, base: assetBaseUrl() },
        [mono.buffer],
      );
      if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
      const nextUrl = URL.createObjectURL(blob);
      audioUrlRef.current = nextUrl;
      setAudioUrl(nextUrl);
      setDuration(Number.isFinite(decoded.duration) ? decoded.duration : null);
      setPeaks(samplePeaks(mono));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not read that audio.");
      setStatus("idle");
    }
  }

  async function onFile(file: File) {
    await analyseBlob(file);
  }

  async function toggleMic() {
    if (recorderRef.current) {
      recorderRef.current.stop();
      recorderRef.current = null;
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = recordingMimeType();
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      const chunks: Blob[] = [];
      recorder.ondataavailable = (event) => chunks.push(event.data);
      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop());
        void analyseBlob(new Blob(chunks, { type: mimeType ?? "audio/webm" }));
      };
      recorder.start();
      recorderRef.current = recorder;
      setStage("Recording microphone…");
    } catch (cause) {
      const denied =
        cause instanceof DOMException &&
        (cause.name === "NotAllowedError" || cause.name === "PermissionDeniedError" || cause.name === "SecurityError");
      setError(
        denied
          ? "Microphone access was denied. You can upload a file instead."
          : "Could not start the microphone. You can upload a file instead.",
      );
    }
  }

  async function chooseChord(chord: string) {
    if (!result || editingIndex === null) return;
    const next = result.segments.map((segment, index) =>
      index === editingIndex
        ? { ...segment, chord: transposeChord(chord, -(transpose + capo)), confidence: 1 }
        : segment,
    );
    setResult({ ...result, segments: next });
    setEditingIndex(null);
    await saveLocalCorrection(id, next);
  }

  const display = (result?.segments ?? []).map((segment) => ({
    ...segment,
    chord: transpose || capo ? transposeChord(segment.chord, transpose + capo) : segment.chord,
    simplified: false,
    uncertain: false,
    startsPhrase: true,
    inversion: null,
    borrowed: false,
    keyChange: false,
  })) as DisplaySegment[];
  const activeIndex = display.findIndex(
    (segment) => currentTime >= segment.start && currentTime < segment.end,
  );
  const meter: MeterInfo | null = result?.meter
    ? {
        signature: result.meter,
        confidence: 0.7,
        bar_times: result.beats.filter((_, index) => index % Number(result.meter![0]) === 0),
      }
    : null;

  return (
    <div className="app-shell app-shell--song">
      <main className="loading-page">
        <h1>Analyse in your browser</h1>
        {status !== "ready" && (
          <>
            <input
              type="file"
              accept="audio/*"
              aria-label="Choose an audio file"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) void onFile(file);
              }}
            />
            <button type="button" onClick={() => void toggleMic()}>
              {recorderRef.current ? "Stop recording" : "Record from microphone"}
            </button>
          </>
        )}
        {status === "processing" && <AnalysisProgress progress={progress} stage={stage} />}
        {error && <p className="error-note" role="alert">{error}</p>}
        {result && (
          <div className="song-page song-page--console">
            <div className="status-chips">
              <span className="status-chip mono">{result.key ?? "Key unknown"}</span>
              {result.bpm && <span className="status-chip mono">{Math.round(result.bpm)} BPM</span>}
              {result.meter && <span className="status-chip mono">{result.meter}</span>}
            </div>
            <div className="key-controls">
              <button type="button" aria-label="Transpose down" onClick={() => setTranspose((value) => value - 1)}>−</button>
              <button type="button" aria-label="Transpose up" onClick={() => setTranspose((value) => value + 1)}>+</button>
              <button type="button" aria-label="Capo up" onClick={() => setCapo((value) => Math.min(12, value + 1))}>Capo +</button>
              <button type="button" aria-label="Capo down" onClick={() => setCapo((value) => Math.max(0, value - 1))}>Capo −</button>
            </div>
            <Waveform songId={id} duration={duration} currentTime={currentTime} peaks={peaks} />
            {audioUrl && (
              <Player songId={id} src={audioUrl} duration={duration} onTimeChange={setCurrentTime} audioRef={audioRef} />
            )}
            <ChordTimeline
              audioRef={audioRef}
              songId={id}
              segments={display}
              currentTime={currentTime}
              activeIndex={activeIndex}
              bpm={result.bpm}
              meter={meter}
              editingIndex={editingIndex}
              saving={false}
              error={null}
              onEdit={setEditingIndex}
              onCancel={() => setEditingIndex(null)}
              onChoose={(chord) => void chooseChord(chord)}
            />
            {display[activeIndex] && <FretboardDiagram
              chord={display[activeIndex].chord}
              showCaption={false}
              voicing={localVoicing(display[activeIndex].chord)}
            />}
          </div>
        )}
      </main>
    </div>
  );
}

function samplePeaks(audio: Float32Array): number[] {
  const count = 96;
  const size = Math.max(1, Math.floor(audio.length / count));
  const peaks: number[] = [];
  for (let index = 0; index < count; index++) {
    let max = 0;
    for (let offset = 0; offset < size; offset++) {
      max = Math.max(max, Math.abs(audio[index * size + offset] ?? 0));
    }
    peaks.push(Math.min(1, max));
  }
  return peaks;
}
