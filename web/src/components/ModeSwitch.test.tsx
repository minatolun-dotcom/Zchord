import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { KeyRegion } from "../types";
import ModeSwitch, { advancedChordFlags, mapChordForMode } from "./ModeSwitch";

it("folds a 7th for beginner mode and marks it simplified", () => {
  expect(mapChordForMode("C7", "beginner")).toEqual({ chord: "C", simplified: true });
});

describe("mapChordForMode", () => {
  it("keeps triads and no-chord untouched in every mode", () => {
    for (const mode of ["beginner", "intermediate", "advanced"] as const) {
      expect(mapChordForMode("C", mode)).toEqual({ chord: "C", simplified: false });
      expect(mapChordForMode("Am", mode)).toEqual({ chord: "Am", simplified: false });
      expect(mapChordForMode("N", mode)).toEqual({ chord: "N", simplified: false });
    }
  });

  it("uses the shared 9-quality fold in intermediate mode", () => {
    for (const chord of ["Gm7", "Dsus2", "Esus4", "Bdim", "Faug"]) {
      expect(mapChordForMode(chord, "intermediate")).toEqual({ chord, simplified: false });
    }
    expect(mapChordForMode("Cmaj7", "intermediate")).toEqual({
      chord: "CM7",
      simplified: true,
    });
    expect(mapChordForMode("D#maj7", "intermediate")).toEqual({
      chord: "EbM7",
      simplified: true,
    });
    expect(mapChordForMode("Cadd9", "intermediate")).toEqual({
      chord: "C",
      simplified: true,
    });
    expect(mapChordForMode("Cmaj7", "beginner")).toEqual({ chord: "C", simplified: true });
  });

  it("keeps slash chords and add9 in advanced mode and folds the slash below it", () => {
    expect(mapChordForMode("C/E", "advanced")).toEqual({ chord: "C/E", simplified: false });
    expect(mapChordForMode("Cadd9", "advanced")).toEqual({
      chord: "Cadd9",
      simplified: false,
    });
    expect(mapChordForMode("C/E", "intermediate")).toEqual({ chord: "C", simplified: true });
    expect(mapChordForMode("C/E", "beginner")).toEqual({ chord: "C", simplified: true });
  });

  it("folds diminished and augmented triads to the nearest beginner triad", () => {
    expect(mapChordForMode("Bdim", "beginner")).toEqual({ chord: "Bm", simplified: true });
    expect(mapChordForMode("Faug", "beginner")).toEqual({ chord: "F", simplified: true });
  });
});

describe("advancedChordFlags", () => {
  const regions: KeyRegion[] = [
    { start: 0, end: 4, key: "C", confidence: 0.8 },
    { start: 4, end: 8, key: "G", confidence: 0.7 },
  ];

  it("flags a genuine inversion when the bass is not the root", () => {
    expect(advancedChordFlags({ chord: "C", bass: "E", start: 1 }, regions).inversion).toBe("E");
    expect(advancedChordFlags({ chord: "C", bass: "C", start: 1 }, regions).inversion).toBeNull();
  });

  it("labels the inversion with the transposed bass", () => {
    expect(advancedChordFlags({ chord: "C", bass: "E", start: 1 }, regions, null, 2).inversion).toBe("F#");
    expect(advancedChordFlags({ chord: "C", bass: "C", start: 1 }, regions, null, 2).inversion).toBeNull();
  });

  it("flags a borrowed chord outside the active key", () => {
    expect(advancedChordFlags({ chord: "Fm", start: 1 }, regions).borrowed).toBe(true);
    expect(advancedChordFlags({ chord: "F", start: 1 }, regions).borrowed).toBe(false);
  });

  it("judges sus by its major core and flags aug as non-diatonic", () => {
    expect(advancedChordFlags({ chord: "Gsus4", start: 1 }, regions).borrowed).toBe(false);
    expect(advancedChordFlags({ chord: "Gsus2", start: 1 }, regions).borrowed).toBe(false);
    expect(advancedChordFlags({ chord: "Caug", start: 1 }, regions).borrowed).toBe(true);
  });

  it("uses the right triads for a minor key", () => {
    const minor: KeyRegion[] = [{ start: 0, end: 8, key: "Am", confidence: 0.8 }];
    expect(advancedChordFlags({ chord: "C", start: 1 }, minor).borrowed).toBe(false);
    expect(advancedChordFlags({ chord: "Em", start: 1 }, minor).borrowed).toBe(false);
    expect(advancedChordFlags({ chord: "F", start: 1 }, minor).borrowed).toBe(false);
    expect(advancedChordFlags({ chord: "Fm", start: 1 }, minor).borrowed).toBe(true);
    expect(advancedChordFlags({ chord: "Am", start: 1 }, minor).borrowed).toBe(false);
  });

  it("flags a key change only when the neighbouring regions differ", () => {
    expect(advancedChordFlags({ chord: "G", start: 4 }, regions, "C").keyChange).toBe(true);
    expect(advancedChordFlags({ chord: "G", start: 4 }, regions, "G").keyChange).toBe(false);
    expect(advancedChordFlags({ chord: "G", start: 1 }, regions, "C").keyChange).toBe(false);
  });
});

describe("ModeSwitch", () => {
  it("offers the three modes and reports the selection", () => {
    const onChange = vi.fn();
    render(<ModeSwitch mode="intermediate" onChange={onChange} />);

    expect(screen.getByRole("group", { name: /chord detail/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Intermediate" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    fireEvent.click(screen.getByRole("button", { name: "Advanced" }));
    expect(onChange).toHaveBeenCalledWith("advanced");
  });
});
