import { describe, expect, it } from "vitest";
import { localVoicing } from "./voicing";

// Expected outputs come from server.theory.voicing() with its default tuning.
const EXPECTED: Record<string, (number | null)[]> = {
  C: [null, null, null, 0, 1, 0],
  Cm: [null, null, 1, 0, 1, null],
  C7: [null, 1, null, 0, 1, 0],
  CM7: [null, 2, null, 0, 1, 0],
  Cdim: [null, null, 1, null, 1, 2],
  Caug: [null, null, null, 1, 1, 0],
  Csus2: [null, null, 0, 0, 1, null],
  Csus4: [null, null, null, 0, 1, 1],
  Cm7: [null, 1, 1, 0, 1, null],
  "C#": [null, null, null, 1, 2, 1],
  "C#m": [null, null, null, 1, 2, 0],
  Eb: [null, 1, 1, 0, null, null],
  "F#": [null, 1, null, null, 2, 2],
  "F#m": [null, 0, null, null, 2, 2],
  Ab: [null, null, 1, 1, 1, null],
  Bb: [null, 1, 0, null, null, 1],
  B: [null, null, 1, null, 0, 2],
  G: [null, null, 0, 0, 0, null],
  Am: [null, 0, null, null, 1, 0],
  Gm: [null, 1, 0, 0, null, null],
  N: [null, null, null, null, null, null],
};

describe("local voicing", () => {
  it("matches the server voicing for every decoded chord family", () => {
    for (const [symbol, expected] of Object.entries(EXPECTED)) {
      expect(localVoicing(symbol), symbol).toEqual(expected);
    }
  });

  it("returns null for an unknown symbol", () => {
    expect(localVoicing("Hmaj9")).toBeNull();
  });
});
