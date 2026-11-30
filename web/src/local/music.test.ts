import { describe, expect, it } from "vitest";
import golden from "../../../tests/fixtures/browser-golden.json";
import { FEATURE } from "./features";
import {
  bpmFromBeats,
  buildLocalSegments,
  estimateBeats,
  estimateKey,
  estimateMeter,
} from "./music";

function pulsingFeatures(
  steps: number,
  period: number,
  accent: (step: number) => number = () => 1,
): Float32Array {
  const features = new Float32Array(steps * FEATURE.nMels * FEATURE.groupFrames);
  for (let step = 1; step < steps; step++) {
    if (step % period !== 0) continue;
    const index = (step * FEATURE.nMels) * FEATURE.groupFrames;
    features[index] = accent(step);
  }
  return features;
}

describe("local music analysis", () => {
  it("detects a regular beat grid from onset flux", () => {
    const beats = estimateBeats(pulsingFeatures(64, 8));
    expect(beats.length).toBeGreaterThan(2);
    expect(Math.abs((bpmFromBeats(beats) ?? 0) - 59)).toBeLessThanOrEqual(5);
  });

  it("keeps the beat grid when strong and weak accents alternate", () => {
    const beats = estimateBeats(pulsingFeatures(64, 8, (step) => (step % 16 === 0 ? 1 : 0.4)));
    expect(Math.abs((bpmFromBeats(beats) ?? 0) - 59)).toBeLessThanOrEqual(5);
  });

  it("documents the half-tempo case when weak beats carry no onset at all", () => {
    // With no evidence at the weak beats the only detectable pulse is the
    // 16-step strong one. Alternating accents above remain at 59 BPM.
    const beats = estimateBeats(pulsingFeatures(64, 8, (step) => (step % 16 === 0 ? 1 : 0)));
    expect(Math.abs((bpmFromBeats(beats) ?? 0) - 29)).toBeLessThanOrEqual(5);
  });

  it("names a C-major sequence as C", () => {
    const result = estimateKey(Array(24).fill("C"));
    expect(result.key).toBe("C");
    expect(result.regions).toHaveLength(1);
  });

  it("counts chord roots correctly for every decoded quality", () => {
    expect(estimateKey(["C7", "Cm", "Cdim", "CM7", "Cm7"]).key).toBe("C");
    expect(estimateKey(["F#m7", "F#sus4", "F#m"]).key).toMatch(/^F#/);
  });

  it("builds monotonic segments with a minimum duration", () => {
    const symbols = Array.from({ length: 30 }, (_, index) => (index === 15 ? "G" : "C"));
    const segments = buildLocalSegments(symbols, [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5], 120);
    expect(segments.length).toBeGreaterThan(0);
    expect(segments.every((segment) => segment.end > segment.start)).toBe(true);
    expect(segments.every((segment, index) => index === 0 || segment.start >= segments[index - 1].start)).toBe(true);
    expect(segments.every((segment) => segment.chord === "C")).toBe(true);
  });

  it("reproduces Python segment boundaries when given the same beats", () => {
    const reference = golden.guitarset;
    const segments = buildLocalSegments(reference.symbols, reference.beats, bpmFromBeats(reference.beats));
    expect(segments).toHaveLength(reference.segments.length);
    segments.forEach((segment, index) => {
      const expected = reference.segments[index];
      expect(segment.chord, `chord ${index}`).toBe(expected.chord);
      expect(Math.abs(segment.start - expected.start), `start ${index}`).toBeLessThanOrEqual(0.25);
      expect(Math.abs(segment.end - expected.end), `end ${index}`).toBeLessThanOrEqual(0.25);
    });
  });

  it("reports a meter when there are enough beats", () => {
    const beats = [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4];
    const segments = [{ start: 0, end: 4, chord: "C", confidence: 0 }];
    expect(["3/4", "4/4"]).toContain(estimateMeter(beats, segments));
  });
});
