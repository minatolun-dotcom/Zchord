import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import golden from "../../../tests/fixtures/browser-golden.json";
import { computeFeatures } from "./dsp";
import { FEATURE } from "./features";

const assets = resolve(process.cwd(), "public/models");

afterEach(() => vi.unstubAllGlobals());

async function assetsForTest() {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const name = url.split("/").pop() ?? "";
      const bytes = readFileSync(resolve(assets, name));
      return {
        ok: true,
        arrayBuffer: async () =>
          bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength),
      };
    }),
  );
  const melModule = await import("./features");
  const base = melModule.assetBaseUrl();
  return { mel: await melModule.loadMel(base), window: await melModule.loadWindow(base) };
}

function syntheticTone(): Float32Array {
  const audio = new Float32Array(FEATURE.sampleRate * 3);
  for (let i = 0; i < audio.length; i++) {
    audio[i] = 0.3 * Math.sin((2 * Math.PI * 261.63 * i) / FEATURE.sampleRate);
  }
  return audio;
}

describe("browser DSP", () => {
  it("produces the same feature shape as the Python extractor", async () => {
    const { mel, window } = await assetsForTest();
    const features = computeFeatures(syntheticTone(), FEATURE.sampleRate, mel, window);
    const [steps, , nMels, group] = golden.synthetic.featuresShape;
    expect(features.length).toBe(steps * nMels * group);
    expect(Array.from(features).every(Number.isFinite)).toBe(true);
  });

  it("matches the Python golden features for the synthetic tone", async () => {
    const { mel, window } = await assetsForTest();
    const features = computeFeatures(syntheticTone(), FEATURE.sampleRate, mel, window);
    const { featureStats, firstStep, featuresShape } = golden.synthetic;
    expect(features.length).toBe(featuresShape[0] * featuresShape[2] * featuresShape[3]);

    let sum = 0;
    let sumSquares = 0;
    let min = Infinity;
    let max = -Infinity;
    for (const value of features) {
      sum += value;
      sumSquares += value * value;
      min = Math.min(min, value);
      max = Math.max(max, value);
    }
    const mean = sum / features.length;
    const std = Math.sqrt(sumSquares / features.length - mean * mean);
    expect(mean).toBeCloseTo(featureStats.mean, 5);
    expect(std).toBeCloseTo(featureStats.std, 5);
    expect(min).toBeCloseTo(featureStats.min, 4);
    expect(max).toBeCloseTo(featureStats.max, 4);

    // firstStep is Python features[0, 0] — 128 mel bands × 16 grouped frames.
    for (let band = 0; band < FEATURE.nMels; band++) {
      for (let frame = 0; frame < FEATURE.groupFrames; frame++) {
        const value = features[band * FEATURE.groupFrames + frame];
        // Float32 output vs Python float64 leaves ~1e-5 rounding noise.
        expect(value, `band ${band} frame ${frame}`).toBeCloseTo(firstStep[band][frame], 3);
      }
    }
  });

  it("handles silence and short input without throwing", async () => {
    const { mel, window } = await assetsForTest();
    expect(() => computeFeatures(new Float32Array(0), 16000, mel, window)).not.toThrow();
    expect(() => computeFeatures(new Float32Array(100), 16000, mel, window)).not.toThrow();
  });
});
