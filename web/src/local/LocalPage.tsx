import { useEffect, useRef, useState } from "react";
import { transposeChord } from "../chords";
import AnalysisProgress from "../components/AnalysisProgress";
import ChordTimeline from "../components/ChordTimeline";
import FretboardDiagram from "../components/FretboardDiagram";
import Player from "../components/Player";
import Waveform from "../components/Waveform";
import type { ChordSegment, DisplaySegment, MeterInfo } from "../types";
import { downmixToMono } from "./dsp";
import { assetBaseUrl } from "./features";
import { createAudioCapture, type AudioCapture } from "./mic";
import { isCorrected, loadLocalSong, mergeSavedCorrections, saveLocalCorrection, saveLocalSong } from "./storage";
import { localVoicing } from "./voicing";

type Result = {
  segments: ChordSegment[];
  beats: number[];
  bpm: number | null;
  key: string | null;
  meter: string | null;
};

const id = "browser-local";

const MIC_DENIED_MESSAGE = "Microphone access was denied. You can upload a file instead.";

function isMicDenied(cause: unknown): boolean {
  const name = (cause as { name?: unknown } | null)?.name;
  return name === "NotAllowedError" || name === "PermissionDeniedError" || name === "SecurityError" || name === "PERMISSION_DENIED";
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
  const captureRef = useRef<AudioCapture | null>(null);
  const audioUrlRef = useRef<string | null>(null);
  const workerRef = useRef<Worker | null>(null);
  const generationRef = useRef(0);
  const correctionsRef = useRef<ChordSegment[]>([]);

  // Restore saved corrections on mount.
  useEffect(() => {
    let cancelled = false;
    void loadLocalSong(id).then((saved) => {
      if (cancelled || !saved) return;
      setResult({ segments: saved.segments, beats: [], bpm: null, key: null, meter: null });
      correctionsRef.current = saved.segments.filter(isCorrected);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  async function analyseBlob(blob: Blob) {
    setError(null);
    // Terminate any in-flight worker and invalidate its messages.
    if (workerRef.current) {
      workerRef.current.terminate();
      workerRef.current = null;
    }
    const generation = ++generationRef.current;
    setResult(null); // clear any stale result
    setStatus("processing");
    setStage("Reading audio");
    setProgress(0.1);

    let context: AudioContext | null = null;
    let mono: Float32Array | null = null;
    let sampleRate = 16000;
    let decodedDuration: number | null = null;
    try {
      const buffer = await blob.arrayBuffer();
      // Decode in the main thread so the worker receives plain PCM at 16 kHz.
      context = new AudioContext({ sampleRate: 16000 });
      const decoded = await context.decodeAudioData(buffer.slice(0));
      mono = downmixToMono(decoded);
      sampleRate = decoded.sampleRate;
      decodedDuration = Number.isFinite(decoded.duration) ? decoded.duration : null;
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not read that audio.");
      setStatus("idle");
      return;
    } finally {
      // Always close the AudioContext (no leak), whether decode succeeded or not.
      if (context) await context.close();
    }
    if (!mono) return;
    const pcm = mono;
    const peaks = samplePeaks(pcm);

    const worker = new Worker(new URL("./analysis.worker.ts", import.meta.url), { type: "module" });
    worker.onmessage = (event: MessageEvent) => {
      const message = event.data as { type: string } & Record<string, unknown>;
      // Ignore messages from a stale worker / previous analysis.
      if (generation !== generationRef.current) return;
      if (message.type === "progress") {
        setStage(String(message.step));
        setProgress(Number(message.value));
      } else if (message.type === "result") {
        const data = message as unknown as Result;
        // Merge saved corrections by nearest start time before saving; never
        // overwrite a corrected chord with a raw model chord.
        const segments = mergeSavedCorrections(data.segments, correctionsRef.current);
        const next: Result = { ...data, segments };
        setResult(next);
        setStatus("ready");
        setProgress(1);
        void saveLocalSong({ id, title: "Browser analysis", segments, createdAt: Date.now() });
        worker.terminate();
        if (workerRef.current === worker) workerRef.current = null;
      } else if (message.type === "error") {
        setError(String(message.message));
        setStatus("idle");
        worker.terminate();
        if (workerRef.current === worker) workerRef.current = null;
      }
    };
    // A newer analysis may have started while we were decoding; drop this worker.
    if (generation !== generationRef.current) {
      worker.terminate();
      return;
    }
    workerRef.current = worker;
    worker.postMessage(
      { type: "analyse", audio: pcm, sampleRate, base: assetBaseUrl() },
      [pcm.buffer],
    );
    if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
    const nextUrl = URL.createObjectURL(blob);
    audioUrlRef.current = nextUrl;
    setAudioUrl(nextUrl);
    setDuration(decodedDuration);
    setPeaks(peaks);
  }

  async function onFile(file: File) {
    await analyseBlob(file);
  }

  async function toggleMic() {
    const capture = captureRef.current;
    if (capture) {
      captureRef.current = null;
      try {
        await analyseBlob(await capture.stop());
      } catch (cause) {
        setStatus("idle");
        setError(isMicDenied(cause) ? MIC_DENIED_MESSAGE : "Could not stop the microphone. You can upload a file instead.");
      }
      return;
    }
    try {
      const next = createAudioCapture();
      await next.start();
      captureRef.current = next;
      setStage("Recording microphone…");
    } catch (cause) {
      captureRef.current = null;
      setError(isMicDenied(cause) ? MIC_DENIED_MESSAGE : "Could not start the microphone. You can upload a file instead.");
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
    correctionsRef.current = next.filter(isCorrected);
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
  const processing = status === "processing";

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
              disabled={processing}
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) void onFile(file);
              }}
            />
            <button type="button" onClick={() => void toggleMic()} disabled={processing}>
              {captureRef.current ? "Stop recording" : "Record from microphone"}
            </button>
          </>
        )}
        {processing && <AnalysisProgress progress={progress} stage={stage} />}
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
