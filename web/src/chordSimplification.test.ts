import { describe, expect, it } from "vitest";
import type { ChordSegment, KeyRegion } from "./types";
import { simplifySegments } from "./chordSimplification";

function seg(chord: string, start: number, end = start + 0.5, confidence = 0.8): ChordSegment {
  return { start, end, chord, confidence };
}

const KEY_C: KeyRegion[] = [{ start: 0, end: 100, key: "C", confidence: 0.9 }];

describe("simplifySegments", () => {
  it("reduces uncertain complex chords to triads in beginner mode", () => {
    const raw = [seg("Gmaj7", 0), seg("Cmaj7", 0.5), seg("Em7", 1), seg("Dadd9", 1.5), seg("D/F#", 2)];
    const out = simplifySegments(raw, "beginner", { strengths: [0.4, 0.3, 0.5, 0.2, 0.4], keyRegions: KEY_C, bpm: 120 });
    expect(out.map((item) => item.chord)).toEqual(["G", "C", "Em", "D", "D"]);
    expect(out.every((item) => item.simplified)).toBe(true);
  });

  it("strips sevenths and suspensions in beginner mode even with strong evidence", () => {
    const raw = [seg("Cmaj7", 0, 2.4), seg("Gsus4", 2.4, 4), seg("Am7", 4, 5)];
    const out = simplifySegments(raw, "beginner", {
      strengths: [0.95, 0.95, 0.95],
      keyRegions: KEY_C,
      bpm: 120,
    });
    expect(out.map((item) => item.chord)).toEqual(["C", "G", "Am"]);
    expect(out.every((item) => item.simplified)).toBe(true);
  });

  it("uses only simple major or minor triads with flat spellings in beginner mode", () => {
    const raw = [
      seg("D#maj7", 0), seg("A#sus4", 0.5), seg("F#7", 1),
      seg("C#m7", 1.5), seg("G#dim", 2), seg("D/F#", 2.5), seg("N", 3),
    ];
    const out = simplifySegments(raw, "beginner", {
      strengths: raw.map(() => 0.95),
      keyRegions: KEY_C,
      bpm: 120,
    });
    expect(out.map((item) => item.chord)).toEqual(["Eb", "Bb", "Gb", "Dbm", "Abm", "D", "N"]);
    expect(out.every((item) => !item.chord.includes("#") && !/maj|sus|dim|aug|\/|\d/.test(item.chord))).toBe(true);
  });

  it("folds extensions and slash basses to the 9-quality view in intermediate mode", () => {
    const raw = [seg("Cmaj7", 0, 2), seg("Gsus4", 2, 2.5), seg("Dadd9", 2.5, 3), seg("D/F#", 3, 3.5)];
    const out = simplifySegments(raw, "intermediate", {
      strengths: [0.9, 0.85, 0.3, 0.9],
      keyRegions: KEY_C,
      bpm: 120,
    });
    expect(out.map((item) => item.chord)).toEqual(["CM7", "Gsus4", "D", "D"]);
  });

  it("folds complex chords in intermediate mode without key evidence", () => {
    const out = simplifySegments([seg("Dadd9", 0, 2, 0.7)], "intermediate", {
      strengths: [0.7],
      keyRegions: null,
      bpm: 120,
    });
    expect(out[0].chord).toBe("D");
  });

  it("preserves detailed harmony in advanced mode", () => {
    const raw = [seg("Cmaj7", 0), seg("D/F#", 0.5), seg("Em7", 1)];
    const out = simplifySegments(raw, "advanced", { strengths: [0.2, 0.3, 0.4], keyRegions: KEY_C, bpm: 120 });
    expect(out.map((item) => item.chord)).toEqual(["Cmaj7", "D/F#", "Em7"]);
    expect(out.every((item) => !item.simplified)).toBe(true);
  });

  it("keeps a non-diatonic chord's pitch with a simple flat spelling", () => {
    const out = simplifySegments([seg("F#m", 0)], "beginner", { strengths: [0.9], keyRegions: KEY_C, bpm: 120 });
    expect(out[0].chord).toBe("Gbm");
  });

  it("marks only real chord changes as phrase starts", () => {
    const raw = [seg("G", 0), seg("G", 0.5), seg("G", 1), seg("D", 1.5), seg("D", 2), seg("Em", 2.5), seg("Em", 3), seg("C", 3.5)];
    const out = simplifySegments(raw, "beginner", {
      strengths: raw.map(() => 0.9),
      keyRegions: KEY_C,
      bpm: 120,
    });
    expect(out.map((item) => item.startsPhrase)).toEqual([true, false, false, true, false, true, false, true]);
  });

  it("does not create a transition for an uncertain chord surrounded by the same chord", () => {
    const raw = [seg("C", 0), seg("G", 0.5), seg("C", 1)];
    const out = simplifySegments(raw, "beginner", {
      strengths: [0.9, 0.2, 0.9],
      keyRegions: KEY_C,
      bpm: 120,
    });
    expect(out[1].startsPhrase).toBe(false);
    expect(out[2].startsPhrase).toBe(false);
  });

  it("keeps a returning chord as a new phrase", () => {
    const raw = [seg("C", 0), seg("G", 0.5), seg("C", 1)];
    const out = simplifySegments(raw, "beginner", {
      strengths: [0.9, 0.9, 0.9],
      keyRegions: KEY_C,
      bpm: 120,
    });
    expect(out.map((item) => item.startsPhrase)).toEqual([true, true, true]);
  });

  it("normalizes enharmonic identities so repeated chords stay blank", () => {
    const raw = [seg("C", 0), seg("B#", 0.5), seg("Db", 1), seg("C#", 1.5)];
    const out = simplifySegments(raw, "advanced", {
      strengths: [0.9, 0.9, 0.9, 0.9],
      keyRegions: KEY_C,
      bpm: 120,
    });
    expect(out.map((item) => item.startsPhrase)).toEqual([true, false, true, false]);
  });

  it("intermediate always shows a 9-quality chord with no slash bass", () => {
    const [segment] = simplifySegments(
      [{ start: 0, end: 1, chord: "C9/E", confidence: 0.9 }],
      "intermediate",
      { keyRegions: [{ start: 0, end: 2, key: "C", confidence: 0.9 }], bpm: 120 },
    );
    expect(segment.chord).toBe("C7");
  });
});
