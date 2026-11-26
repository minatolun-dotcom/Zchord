import { describe, expect, it } from "vitest";
import { pitchClass, transposeChord } from "./chords";

describe("transposeChord", () => {
  it("shifts the root and keeps the quality", () => {
    expect(transposeChord("C", 2)).toBe("D");
    expect(transposeChord("Am", -1)).toBe("G#m");
    expect(transposeChord("F#7", 5)).toBe("B7");
  });

  it("leaves silence alone", () => {
    expect(transposeChord("N", 3)).toBe("N");
  });
});

describe("pitchClass", () => {
  it("reads the root semitone of a chord symbol", () => {
    expect(pitchClass("C7")).toBe(0);
    expect(pitchClass("F#m")).toBe(6);
    expect(pitchClass("Bb")).toBe(10);
  });

  it("returns null for silence or an unreadable symbol", () => {
    expect(pitchClass("N")).toBeNull();
    expect(pitchClass("?")).toBeNull();
  });
});
