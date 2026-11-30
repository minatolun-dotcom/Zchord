import * as ort from "onnxruntime-web";
import wasmBinaryUrl from "onnxruntime-web/ort-wasm-simd-threaded.jsep.wasm?url";
import wasmModuleUrl from "onnxruntime-web/ort-wasm-simd-threaded.jsep.mjs?url";
import { computeFeatures } from "./dsp";
import { FEATURE, assetUrl, decodeSymbol } from "./features";

export interface ModelSession {
  run(feeds: Record<string, unknown>): Promise<Record<string, { data: Float32Array }>>;
}

export async function createOnnxSession(base: string): Promise<ModelSession> {
  ort.env.wasm.wasmPaths = {
    wasm: assetUrl(wasmBinaryUrl, base),
    mjs: assetUrl(wasmModuleUrl, base),
  };
  // Pin single-threaded WASM: no SharedArrayBuffer / cross-origin isolation needed.
  ort.env.wasm.numThreads = 1;
  return (await ort.InferenceSession.create(assetUrl("models/learned.onnx", base), {
    executionProviders: ["wasm"],
  })) as unknown as ModelSession;
}

/** Silent or sub-window audio has no evidence — never fabricate chords. */
export function hasSignal(audio: Float32Array): boolean {
  if (audio.length < FEATURE.nFft) return false;
  let peak = 0;
  for (let index = 0; index < audio.length; index++) {
    peak = Math.max(peak, Math.abs(audio[index]));
  }
  return peak > 1e-5;
}

export async function runModel(
  session: ModelSession,
  features: Float32Array,
  onProgress?: (done: number, total: number) => void,
): Promise<string[]> {
  const steps = Math.floor(features.length / (FEATURE.nMels * FEATURE.groupFrames));
  const symbols: string[] = [];
  const batch = 400;
  for (let start = 0; start < steps; start += batch) {
    const count = Math.min(batch, steps - start);
    const slice = features.slice(
      start * FEATURE.nMels * FEATURE.groupFrames,
      (start + count) * FEATURE.nMels * FEATURE.groupFrames,
    );
    const output = await session.run({
      input: new ort.Tensor("float32", slice, [count, 1, FEATURE.nMels, FEATURE.groupFrames]),
    });
    const logits = output.logits.data;
    for (let step = 0; step < count; step++) {
      let best = 0;
      for (let cls = 1; cls < FEATURE.classes; cls++) {
        if (logits[step * FEATURE.classes + cls] > logits[step * FEATURE.classes + best]) {
          best = cls;
        }
      }
      symbols.push(decodeSymbol(best));
    }
    onProgress?.(start + count, steps);
  }
  return symbols;
}

export async function analyse(
  audio: Float32Array,
  sampleRate: number,
  mel: Float32Array,
  window: Float32Array,
  session: ModelSession,
): Promise<{ features: Float32Array; symbols: string[] }> {
  if (!hasSignal(audio)) return { features: new Float32Array(0), symbols: [] };
  const features = computeFeatures(audio, sampleRate, mel, window);
  const symbols = await runModel(session, features);
  return { features, symbols };
}
