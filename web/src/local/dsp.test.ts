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
  return { mel: await melModule.loadMel(), window: await melModule.loadWindow() };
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

  it("handles silence and short input without throwing", async () => {
    const { mel, window } = await assetsForTest();
    expect(() => computeFeatures(new Float32Array(0), 16000, mel, window)).not.toThrow();
    expect(() => computeFeatures(new Float32Array(100), 16000, mel, window)).not.toThrow();
  });
});
