import { describe, expect, it, vi } from "vitest";
import golden from "../../../tests/fixtures/browser-golden.json";
import { analyse, runModel, type ModelSession } from "./analysis";
import { FEATURE, decodeSymbol } from "./features";

function sessionWith(classes: number[]): ModelSession {
  return {
    run: vi.fn(async () => {
      const logits = new Float32Array(classes.length * FEATURE.classes);
      classes.forEach((value, index) => {
        logits[index * FEATURE.classes + value] = 1;
      });
      return { logits: { data: logits } };
    }),
  };
}

describe("model decoding", () => {
  it("uses the Python vocabulary for all 109 classes", () => {
    expect(golden.vocabulary).toHaveLength(FEATURE.classes);
    golden.vocabulary.forEach((symbol, index) => expect(decodeSymbol(index)).toBe(symbol));
  });

  it("decodes class indices using the shared vocabulary", async () => {
    const features = new Float32Array(3 * FEATURE.nMels * FEATURE.groupFrames);
    const symbols = await runModel(sessionWith([0, 10, 108]), features);
    expect(symbols).toEqual([golden.vocabulary[0], golden.vocabulary[10], golden.vocabulary[108]]);
  });

  it("reports progress from the model batches", async () => {
    const features = new Float32Array(2 * FEATURE.nMels * FEATURE.groupFrames);
    const progress = vi.fn();
    await runModel(sessionWith([0, 0]), features, progress);
    expect(progress).toHaveBeenCalledWith(2, 2);
  });

  it("skips inference for silent and very short audio", async () => {
    const session = sessionWith([0]);
    const silent = await analyse(new Float32Array(16000), 16000, new Float32Array(), new Float32Array(), session);
    expect(silent).toEqual({ features: new Float32Array(0), symbols: [] });
    const short = await analyse(new Float32Array(100), 16000, new Float32Array(), new Float32Array(), session);
    expect(short.symbols).toEqual([]);
    expect(session.run).not.toHaveBeenCalled();
  });
});
