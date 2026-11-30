import { describe, expect, it, vi } from "vitest";
import { runModel, type ModelSession } from "./analysis";
import { FEATURE } from "./features";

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
  it("decodes class indices using the shared vocabulary", async () => {
    // 0=C, 10=A7 (A root + quality index 1? verified via decodeSymbol), 108=N
    const features = new Float32Array(3 * FEATURE.nMels * FEATURE.groupFrames);
    const symbols = await runModel(sessionWith([0, 10, 108]), features);
    expect(symbols[0]).toBe("C");
    expect(symbols[2]).toBe("N");
    expect(symbols).toHaveLength(3);
  });

  it("reports progress from the model batches", async () => {
    const features = new Float32Array(2 * FEATURE.nMels * FEATURE.groupFrames);
    const progress = vi.fn();
    await runModel(sessionWith([0, 0]), features, progress);
    expect(progress).toHaveBeenCalledWith(2, 2);
  });
});
