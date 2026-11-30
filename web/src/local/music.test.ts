import { describe, expect, it } from "vitest";
import { FEATURE } from "./features";
import {
  bpmFromBeats,
  buildLocalSegments,
  estimateBeats,
  estimateKey,
  estimateMeter,
} from "./music";

function pulsingFeatures(steps: number, period: number): Float32Array {
  const features = new Float32Array(steps * FEATURE.nMels * FEATURE.groupFrames);
  for (let step = 1; step < steps; step++) {
    if (step % period !== 0) continue;
    const index = (step * FEATURE.nMels) * FEATURE.groupFrames;
    features[index] = step % (period * 2) === 0 ? 1 : 0;
  }
  return features;
}

describe("local music analysis", () => {
  it("detects a regular beat grid from onset flux", () => {
    const beats = estimateBeats(pulsingFeatures(64, 8));
    expect(beats.length).toBeGreaterThan(2);
    const bpm = bpmFromBeats(beats);
    expect(bpm).not.toBeNull();
    expect(Math.abs((bpm ?? 0) - 59)).toBeLessThanOrEqual(5);
  });

  it("names a C-major sequence as C", () => {
    const result = estimateKey(Array(24).fill("C"));
    expect(result.key).toBe("C");
    expect(result.regions).toHaveLength(1);
  });

  it("builds monotonic segments with a minimum duration", () => {
    const symbols = Array.from({ length: 30 }, (_, index) => (index === 15 ? "G" : "C"));
    const segments = buildLocalSegments(symbols, [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5], 120);
    expect(segments.length).toBeGreaterThan(0);
    expect(segments.every((segment) => segment.end > segment.start)).toBe(true);
    expect(segments.every((segment, index) => index === 0 || segment.start >= segments[index - 1].start)).toBe(true);
    expect(segments.every((segment) => segment.chord === "C")).toBe(true);
  });

  it("reports a meter when there are enough beats", () => {
    const beats = [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4];
    const segments = [{ start: 0, end: 4, chord: "C", confidence: 0 }];
    expect(["3/4", "4/4"]).toContain(estimateMeter(beats, segments));
  });
});
