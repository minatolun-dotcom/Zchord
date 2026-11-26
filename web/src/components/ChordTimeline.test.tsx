import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ChordSegment } from "../types";
import ChordTimeline, { TIMELINE_GAP_PX } from "./ChordTimeline";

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

function renderTimeline(currentTime: number, activeIndex: number) {
  return render(
    <ChordTimeline
      segments={manySegments()}
      currentTime={currentTime}
      activeIndex={activeIndex}
      editingIndex={null}
      saving={false}
      error={null}
      onEdit={vi.fn()}
      onCancel={vi.fn()}
      onChoose={vi.fn()}
    />,
  );
}

afterEach(() => cleanup());

describe("ChordTimeline", () => {
  it("keeps all 64 short labels readable and derives the playhead from rendered widths", () => {
    const { container } = renderTimeline(10.5, 10);
    const blocks = screen.getAllByRole("button", { name: /^Change chord/ });
    expect(blocks).toHaveLength(SEGMENT_COUNT);

    const widths = blocks.map((block) => px(block.style.width));
    expect(widths.every((width) => width > 0)).toBe(true);
    expect(Math.min(...widths)).toBeGreaterThanOrEqual(72);
    expect(screen.getByText("0:10 Am")).toBeInTheDocument();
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
});
