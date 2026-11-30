export const ROOTS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"] as const;
export const QUALITIES = ["", "m", "7", "M7", "dim", "aug", "sus2", "sus4", "m7"] as const;

export const FEATURE = {
  sampleRate: 16000,
  nFft: 2048,
  hopLength: 256,
  nMels: 128,
  fmin: 0,
  fmax: 11025,
  eps: 1.0,
  // server/learned_features.py uses round(16000 / 256) = 62 (banker's rounding).
  localMeanRadius: 62,
  groupFrames: 16,
  groupHop: 8,
  classes: 109,
} as const;

/**
 * Absolute URL of the static site's root. Computed on the main thread (where
 * `document` exists) and passed into the worker, which has no `document`.
 */
export function assetBaseUrl(): string {
  return new URL(import.meta.env.BASE_URL || "./", document.baseURI).toString();
}

export function assetUrl(path: string, base: string): string {
  const root = base.endsWith("/") ? base : `${base}/`;
  return new URL(path.replace(/^\//, ""), root).toString();
}

async function loadFloats(path: string, base: string): Promise<Float32Array> {
  const response = await fetch(assetUrl(path, base));
  if (!response.ok) throw new Error(`Missing model asset: ${path}`);
  return new Float32Array(await response.arrayBuffer());
}

export function loadMel(base: string): Promise<Float32Array> {
  return loadFloats("models/mel.bin", base);
}

export function loadWindow(base: string): Promise<Float32Array> {
  return loadFloats("models/window.bin", base);
}

export function decodeSymbol(index: number): string {
  if (index === FEATURE.classes - 1) return "N";
  return ROOTS[Math.floor(index / QUALITIES.length)] + QUALITIES[index % QUALITIES.length];
}
