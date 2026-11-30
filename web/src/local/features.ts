export const FEATURE = {
  sampleRate: 16000,
  nFft: 2048,
  hopLength: 256,
  nMels: 128,
  fmin: 0,
  fmax: 11025,
  eps: 1.0,
  localMeanRadius: 100,
  groupFrames: 16,
  groupHop: 8,
  classes: 109,
} as const;

async function loadFloats(path: string): Promise<Float32Array> {
  const url = new URL(path, globalThis.location?.href ?? "http://localhost/");
  const response = await fetch(url.toString());
  if (!response.ok) throw new Error(`Missing model asset: ${path}`);
  return new Float32Array(await response.arrayBuffer());
}

export function loadMel(): Promise<Float32Array> {
  return loadFloats("/models/mel.bin");
}

export function loadWindow(): Promise<Float32Array> {
  return loadFloats("/models/window.bin");
}

export const MODEL_URL = "/models/learned.onnx";

export function decodeSymbol(index: number): string {
  const roots = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];
  const qualities = ["", "m", "7", "M7", "dim", "aug", "sus2", "sus4", "m7"];
  if (index === FEATURE.classes - 1) return "N";
  return roots[Math.floor(index / qualities.length)] + qualities[index % qualities.length];
}
