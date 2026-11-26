import { describe, expect, it } from "vitest";
import { transposeChord } from "./chords";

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
