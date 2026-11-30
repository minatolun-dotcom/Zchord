import { computeFeatures } from "./dsp";
import { FEATURE, decodeSymbol, MODEL_URL } from "./features";

export interface ModelSession {
  run(feeds: Record<string, unknown>): Promise<Record<string, { data: Float32Array }>>;
}

export async function createOnnxSession(): Promise<ModelSession> {
  const ort = await import("onnxruntime-web");
  ort.env.wasm.wasmPaths = "/wasm/";
  return (await ort.InferenceSession.create(MODEL_URL, {
    executionProviders: ["wasm"],
  })) as unknown as ModelSession;
}

export async function runModel(
  session: ModelSession,
  features: Float32Array,
  onProgress?: (done: number, total: number) => void,
): Promise<string[]> {
  const steps = features.length / (FEATURE.nMels * FEATURE.groupFrames);
  const symbols: string[] = [];
  const batch = 400;
  for (let start = 0; start < steps; start += batch) {
    const count = Math.min(batch, steps - start);
    const slice = features.slice(
      start * FEATURE.nMels * FEATURE.groupFrames,
      (start + count) * FEATURE.nMels * FEATURE.groupFrames,
    );
    const output = await session.run({
      input: { data: slice, dims: [count, 1, FEATURE.nMels, FEATURE.groupFrames], type: "float32" },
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
  const features = computeFeatures(audio, sampleRate, mel, window);
  const symbols = await runModel(session, features);
  return { features, symbols };
}
