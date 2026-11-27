import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ChordSegment, DisplaySegment } from "../types";
import ChordTimeline, { TIMELINE_GAP_PX, beatCells } from "./ChordTimeline";

const SEGMENT_COUNT = 64; // a three-minute song produces far more than this
const CHORDS = ["C", "G", "Am", "F"];

function manySegments(): ChordSegment[] {
  return Array.from({ length: SEGMENT_COUNT }, (_, index) => ({
    start: index,
    end: index + 1,
    chord: CHORDS[index % CHORDS.length],
    confidence: 0.9,
  }));
}

function px(value: string): number {
  const parsed = Number.parseFloat(value);
  expect(Number.isFinite(parsed)).toBe(true);
  return parsed;
}

function renderTimeline(currentTime: number, activeIndex: number, bpm?: number) {
  return render(
    <ChordTimeline
      segments={manySegments()}
      currentTime={currentTime}
      activeIndex={activeIndex}
      bpm={bpm}
      editingIndex={null}
      saving={false}
      error={null}
      onEdit={vi.fn()}
      onCancel={vi.fn()}
      onChoose={vi.fn()}
    />,
  );
}

describe("beatCells", () => {
  it("shows a chord only on the first beat of its run", () => {
    const cells = beatCells(
      [
        { start: 0, end: 2, chord: "C", confidence: 0.9 },
        { start: 2, end: 4, chord: "G", confidence: 0.8 },
      ],
      120,
    );
    expect(cells).toHaveLength(8);
    expect(cells.filter((cell) => cell.showChord).map((cell) => cell.chord)).toEqual(["C", "G"]);
    expect(cells[0].beat).toBe(0);
    expect(cells[4].beat).toBe(4);
    expect(cells[1].segmentIndex).toBe(0);
  });
});

function phraseSegments(values: Array<[string, number, boolean?]>): DisplaySegment[] {
  return values.map(([chord, start, phrase], index) => ({
    start,
    end: start + 0.5,
    chord,
    confidence: 0.9,
    simplified: false,
    uncertain: false,
    startsPhrase: phrase ?? index === 0,
    inversion: null,
    borrowed: false,
    keyChange: false,
  }));
}

describe("beat labels", () => {
  it("blanks repeated chords and re-labels a returning chord", () => {
    const cells = beatCells(
      phraseSegments([
        ["G", 0], ["G", 0.5, false], ["G", 1, false],
        ["D", 1.5, true], ["D", 2, false],
        ["Em", 2.5, true], ["Em", 3, false],
        ["C", 3.5, true],
      ]),
      120,
    );
    expect(cells.map((cell) => (cell.showChord ? cell.chord : ""))).toEqual([
      "G", "", "", "D", "", "Em", "", "C",
    ]);
  });

  it("uses normalized identity so enharmonic repeats stay blank", () => {
    const cells = beatCells(
      phraseSegments([["C", 0], ["B#", 0.5, false], ["Db", 1, true], ["C#", 1.5, false]]),
      120,
    );
    expect(cells.map((cell) => (cell.showChord ? cell.chord : ""))).toEqual(["C", "", "Db", ""]);
  });

  it("aligns a between-beat change to the nearest beat", () => {
    const cells = beatCells(
      phraseSegments([
        ["C", 0, true],
        ["G", 1.2, true],
      ]),
      120,
    );
    expect(cells[2].showChord).toBe(true);
    expect(cells[2].chord).toBe("G");
  });

  it("keeps uncertain isolated changes unlabelled", () => {
    const cells = beatCells(
      phraseSegments([["C", 0], ["G", 0.5, false], ["C", 1, false]]),
      120,
    );
    expect(cells.map((cell) => (cell.showChord ? cell.chord : ""))).toEqual(["C", "", ""]);
  });
});

afterEach(() => cleanup());

describe("ChordTimeline", () => {
  it("shows only bold chord names and keeps every block readable", () => {
    const { container } = renderTimeline(10.5, 10);
    const blocks = screen.getAllByRole("button", { name: /^Change chord/ });
    expect(blocks).toHaveLength(SEGMENT_COUNT);
    expect(blocks[10]).toHaveTextContent("Am");
    expect(blocks[10].textContent).not.toMatch(/\d+:\d\d/);

    const widths = blocks.map((block) => px(block.style.width));
    expect(widths.every((width) => width > 0)).toBe(true);
    expect(Math.min(...widths)).toBeGreaterThanOrEqual(72);
    expect(blocks[10]).toHaveClass("is-active");
    expect(blocks[10]).toHaveAttribute("aria-current", "true");
    expect(container.querySelector(".timeline")).toHaveAttribute("tabindex", "0");

    const playhead = container.querySelector<HTMLElement>(".playhead");
    expect(playhead).not.toBeNull();
    const expectedLeft =
      widths
        .slice(0, 10)
        .reduce((sum, width) => sum + width + TIMELINE_GAP_PX, 0) +
      0.5 * widths[10];
    expect(px(playhead!.style.left)).toBeCloseTo(expectedLeft, 5);
  });

  it("places the playhead at the far edge once the last chord has ended", () => {
    const { container } = renderTimeline(64, SEGMENT_COUNT - 1);
    const widths = screen
      .getAllByRole("button", { name: /^Change chord/ })
      .map((block) => px(block.style.width));
    const expectedLeft =
      widths.reduce((sum, width) => sum + width + TIMELINE_GAP_PX, 0) -
      TIMELINE_GAP_PX;
    const playhead = container.querySelector<HTMLElement>(".playhead");
    expect(playhead).not.toBeNull();
    expect(px(playhead!.style.left)).toBeCloseTo(expectedLeft, 5);
  });

  it("renders one cell per beat and blanks continuation beats", () => {
    render(
      <ChordTimeline
        segments={[
          { start: 0, end: 2, chord: "C", confidence: 0.9 },
          { start: 2, end: 4, chord: "G", confidence: 0.8 },
        ]}
        currentTime={0.25}
        activeIndex={0}
        bpm={120}
        editingIndex={null}
        saving={false}
        error={null}
        onEdit={vi.fn()}
        onCancel={vi.fn()}
        onChoose={vi.fn()}
      />,
    );
    const cells = screen.getAllByRole("button", { name: /^(Change|Continuation)/ });
    expect(cells).toHaveLength(8);
    expect(cells.filter((cell) => cell.textContent === "C" || cell.textContent === "G")).toHaveLength(2);
    expect(cells[1].textContent).toBe("");
  });

  it("draws bar separators from the song tempo", () => {
    const { container } = renderTimeline(3, 3, 120);
    const lines = container.querySelectorAll(".bar-line");
    // Four beats per bar at 120 BPM = one bar every two seconds.
    expect(lines.length).toBeGreaterThanOrEqual(4);
    const positions = Array.from(lines).map((line) => px((line as HTMLElement).style.left));
    expect(positions[0]).toBeGreaterThan(0);
  });

  it("glides the active highlight between beats instead of jumping", () => {
    const props = {
      segments: [
        { start: 0, end: 2, chord: "C", confidence: 0.9 },
        { start: 2, end: 4, chord: "G", confidence: 0.8 },
      ],
      activeIndex: 0,
      bpm: 120,
      editingIndex: null,
      saving: false,
      error: null,
      onEdit: vi.fn(),
      onCancel: vi.fn(),
      onChoose: vi.fn(),
    };
    const { container, rerender } = render(
      <ChordTimeline {...props} currentTime={0} />,
    );
    const highlight = container.querySelector<HTMLElement>(".beat-highlight");
    expect(highlight).not.toBeNull();
    expect(highlight!.style.transform).toContain("0px");

    rerender(<ChordTimeline {...props} currentTime={1.25} />);
    expect(highlight!.style.transform).toContain("116px");
  });
});
