import { analyse, createOnnxSession, type ModelSession } from "./analysis";
import { loadMel, loadWindow } from "./features";
import {
  bpmFromBeats,
  buildLocalSegments,
  estimateBeats,
  estimateKey,
  estimateMeter,
} from "./music";

let session: ModelSession | null = null;

self.onmessage = async (event: MessageEvent) => {
  const message = event.data as {
    type: string;
    audio?: Float32Array;
    sampleRate?: number;
    base?: string;
  };
  if (message.type !== "analyse" || !message.audio) return;
  try {
    const post = (data: unknown) => (self as unknown as Worker).postMessage(data);
    const base = message.base ?? "http://localhost/";
    post({ type: "progress", step: "features", value: 0.1 });
    const [mel, window] = await Promise.all([loadMel(base), loadWindow(base)]);
    session ??= await createOnnxSession(base);
    post({ type: "progress", step: "model", value: 0.45 });
    const { features, symbols } = await analyse(
      message.audio,
      message.sampleRate ?? 16000,
      mel,
      window,
      session,
    );
    post({ type: "progress", step: "rhythm", value: 0.8 });
    const beats = estimateBeats(features);
    const bpm = bpmFromBeats(beats);
    const segments = buildLocalSegments(symbols, beats, bpm);
    const keyInfo = estimateKey(symbols);
    post({
      type: "result",
      features,
      symbols,
      segments,
      beats,
      bpm,
      key: keyInfo.key,
      key_regions: keyInfo.regions,
      meter: estimateMeter(beats, segments),
    });
  } catch (error) {
    (self as unknown as Worker).postMessage({
      type: "error",
      message: error instanceof Error ? error.message : String(error),
    });
  }
};

export {};
