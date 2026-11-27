import "@testing-library/jest-dom/vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useRef } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ChordSegment, DisplaySegment, MeterInfo } from "../types";
import ChordTimeline, { beatCells } from "./ChordTimeline";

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

function renderTimeline(currentTime: number, activeIndex: number, bpm?: number, meter?: MeterInfo | null) {
  return render(
    <ChordTimeline
      segments={manySegments()}
      currentTime={currentTime}
      activeIndex={activeIndex}
      bpm={bpm}
      meter={meter}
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

  it("keeps bar tints through bar 16 when the BPM is rounded to 121.3", () => {
    // The server stores bar starts on the real 0.4946 s beat grid; the UI
    // rebuilds cells from 60 / 121.3, which drifts by ~0.0006 s by bar 16.
    const trueBeatSeconds = 0.4946;
    const barTimes = Array.from({ length: 17 }, (_, bar) => bar * 4 * trueBeatSeconds);
    const segments: ChordSegment[] = barTimes.map((start, bar) => ({
      start,
      end: start + 4 * trueBeatSeconds,
      chord: bar % 2 === 0 ? "C" : "G",
      confidence: 0.9,
    }));

    const cells = beatCells(segments, 121.3, {
      signature: "4/4",
      confidence: 0.8,
      bar_times: barTimes,
    });

    expect(cells.filter((cell) => cell.isBarStart).map((cell) => cell.beat)).toEqual(
      barTimes.map((_, bar) => bar * 4),
    );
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

describe("coordinated beat scroll", () => {
  let frames: FrameRequestCallback[];
  let cancel: ReturnType<typeof vi.fn>;
  let widthDescriptor: PropertyDescriptor | undefined;
  let hiddenDescriptor: PropertyDescriptor | undefined;
  let hidden = false;

  function AnimatedTimeline({ currentTime = 0 }: { currentTime?: number }) {
    const audioRef = useRef<HTMLAudioElement | null>(null);
    return (
      <div>
        <audio ref={audioRef} data-testid="audio" />
        <ChordTimeline
          audioRef={audioRef}
          songId="song-a"
          segments={phraseSegments([
            ["C", 0], ["G", 0.5], ["Am", 1], ["F", 1.5],
            ["C", 2], ["G", 2.5], ["Am", 3], ["F", 3.5],
          ])}
          currentTime={currentTime}
          activeIndex={0}
          bpm={120}
          editingIndex={null}
          saving={false}
          error={null}
          onEdit={vi.fn()}
          onCancel={vi.fn()}
          onChoose={vi.fn()}
        />
      </div>
    );
  }

  function setupAudio() {
    return screen.getByTestId("audio") as HTMLAudioElement;
  }

  beforeEach(() => {
    frames = [];
    hidden = false;
    cancel = vi.fn();
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
      frames.push(callback);
      return frames.length;
    });
    vi.stubGlobal("cancelAnimationFrame", cancel);
    vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    widthDescriptor = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "clientWidth");
    Object.defineProperty(HTMLElement.prototype, "clientWidth", { configurable: true, get: () => 220 });
    hiddenDescriptor = Object.getOwnPropertyDescriptor(document, "hidden");
    Object.defineProperty(document, "hidden", { configurable: true, get: () => hidden });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    if (widthDescriptor) Object.defineProperty(HTMLElement.prototype, "clientWidth", widthDescriptor);
    else delete (HTMLElement.prototype as unknown as { clientWidth?: number }).clientWidth;
    if (hiddenDescriptor) Object.defineProperty(document, "hidden", hiddenDescriptor);
    else delete (document as unknown as { hidden?: boolean }).hidden;
  });

  function transform(container: HTMLElement): string {
    return container.querySelector<HTMLElement>(".timeline-track")!.style.transform;
  }

  it("has no playhead, yellow boundary or independently moving highlight overlays", () => {
    const { container } = render(<AnimatedTimeline />);
    expect(container.querySelector(".playhead")).toBeNull();
    expect(container.querySelector(".bar-line")).toBeNull();
    expect(container.querySelector(".beat-highlight")).toBeNull();
    expect(container.querySelector(".timeline-track")).not.toBeNull();
  });

  it("derives continuous scroll from the audio clock via one animation loop", () => {
    const { container } = render(<AnimatedTimeline />);
    const audio = setupAudio();
    const track = container.querySelector<HTMLElement>(".timeline-track")!;
    // Symmetric padding lets the first beat sit in the centre of the viewport.
    expect(px(track.style.paddingLeft)).toBeGreaterThan(0);

    act(() => { fireEvent.play(audio); });
    expect(frames).toHaveLength(1);

    act(() => { audio.currentTime = 1.25; frames[frames.length - 1]?.(1000); });
    const first = transform(container);
    // 1.25 s at 120 BPM = 2.5 beats; continuous position, not a beat jump.
    expect(first).toBe("translate3d(-145px,0,0)");

    // A fraction of a beat later the track has moved a fraction of a cell —
    // no waiting for a beat boundary and no CSS transition restart.
    act(() => { audio.currentTime = 1.75; frames[frames.length - 1]?.(1016); });
    expect(transform(container)).not.toBe(first);
    // Exactly one successor per frame: a single loop, never a second one.
    expect(frames).toHaveLength(3);
  });

  it("moves the active beat from the audio clock, without waiting for React time updates", () => {
    const { container } = render(<AnimatedTimeline />);
    const audio = setupAudio();
    const cells = () => Array.from(container.querySelectorAll<HTMLElement>(".beat-cell"));

    // The currentTime prop stays 0 for the whole test; only the audio clock moves.
    expect(cells()[0]).toHaveClass("is-active");
    act(() => { fireEvent.play(audio); });

    act(() => { audio.currentTime = 1.25; frames[frames.length - 1]?.(1000); });
    expect(cells()[2]).toHaveClass("is-active");
    expect(cells()[2]).toHaveAttribute("aria-current", "true");
    expect(cells()[0]).not.toHaveClass("is-active");

    act(() => { audio.currentTime = 2.25; frames[frames.length - 1]?.(1016); });
    expect(cells()[4]).toHaveClass("is-active");
    expect(cells()[2]).not.toHaveClass("is-active");

    act(() => { audio.currentTime = 3.25; fireEvent.seeked(audio); });
    expect(cells()[6]).toHaveClass("is-active");
    expect(cells()[4]).not.toHaveClass("is-active");
  });

  it("keeps a single loop when play fires repeatedly", () => {
    render(<AnimatedTimeline />);
    const audio = setupAudio();
    act(() => { fireEvent.play(audio); });
    act(() => { fireEvent.play(audio); });
    act(() => { fireEvent.play(audio); });
    expect(frames).toHaveLength(1);
  });

  it("pauses immediately and resumes from the exact audio position", () => {
    const { container } = render(<AnimatedTimeline />);
    const audio = setupAudio();

    act(() => { fireEvent.play(audio); });
    act(() => { audio.currentTime = 1.25; frames[frames.length - 1]?.(1000); });
    const pausedAt = transform(container);

    act(() => { fireEvent.pause(audio); });
    expect(cancel).toHaveBeenCalled();
    const count = frames.length;
    act(() => { frames[count - 1]?.(1200); });
    expect(frames).toHaveLength(count);
    expect(transform(container)).toBe(pausedAt);

    act(() => { audio.currentTime = 1.5; fireEvent.play(audio); });
    act(() => { frames[frames.length - 1]?.(1300); });
    expect(transform(container)).not.toBe(pausedAt);
    expect(frames).toHaveLength(count + 2);
  });

  it("repositions on seek without scrolling through the song", () => {
    const { container } = render(<AnimatedTimeline />);
    const audio = setupAudio();
    act(() => { fireEvent.play(audio); });
    const count = frames.length;

    act(() => { audio.currentTime = 8; fireEvent.seeked(audio); });
    expect(transform(container)).not.toBe("translate3d(0px,0,0)");
    expect(frames).toHaveLength(count);
  });

  it("stops on song completion", () => {
    render(<AnimatedTimeline />);
    const audio = setupAudio();
    act(() => { fireEvent.play(audio); });
    expect(frames).toHaveLength(1);
    act(() => { fireEvent.ended(audio); });
    expect(cancel).toHaveBeenCalled();
    expect(frames).toHaveLength(1);
  });

  it("throttles in a background tab and resumes from the audio clock when visible", () => {
    const { container } = render(<AnimatedTimeline />);
    const audio = setupAudio();
    act(() => { fireEvent.play(audio); });
    expect(frames).toHaveLength(1);

    hidden = true;
    act(() => { document.dispatchEvent(new Event("visibilitychange")); });
    const count = frames.length;
    act(() => { frames[count - 1]?.(1400); });
    expect(frames).toHaveLength(count);

    hidden = false;
    act(() => { audio.currentTime = 3.5; document.dispatchEvent(new Event("visibilitychange")); });
    expect(frames).toHaveLength(count + 1);
    act(() => { frames[frames.length - 1]?.(1500); });
    expect(transform(container)).not.toBe("translate3d(0px,0,0)");
  });

  it("does not run a continuous loop when reduced motion is requested", () => {
    vi.mocked(window.matchMedia).mockReturnValue({
      matches: true,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    } as unknown as MediaQueryList);
    const { container } = render(<AnimatedTimeline />);
    const audio = setupAudio();
    act(() => { fireEvent.play(audio); });
    expect(frames).toHaveLength(0);
    expect(transform(container)).toContain("translate3d(");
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
    expect(container.querySelector(".playhead")).toBeNull();
    expect(container.querySelector(".timeline-track")).not.toBeNull();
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

  it("marks detected bar starts with a subtle tint and no vertical separator line", () => {
    const { container } = renderTimeline(3, 3, 120, { signature: "4/4", confidence: 0.8, bar_times: [0, 2, 4, 6, 8, 10] });
    expect(container.querySelectorAll(".bar-line")).toHaveLength(0);
    // Four beats per bar at 120 BPM; bar starts are a subtle tint, not a line.
    expect(container.querySelectorAll(".beat-cell.is-bar-start").length).toBeGreaterThan(3);
  });

  it("marks the first and third beat cells of the detected bars", () => {
    const { container } = render(
      <ChordTimeline
        segments={[
          { start: 0, end: 4, chord: "C", confidence: 0.9 },
          { start: 4, end: 6, chord: "G", confidence: 0.8 },
        ]}
        currentTime={0}
        activeIndex={0}
        bpm={60}
        meter={{ signature: "4/4", confidence: 0.8, bar_times: [0, 2] }}
        editingIndex={null}
        saving={false}
        error={null}
        onEdit={vi.fn()}
        onCancel={vi.fn()}
        onChoose={vi.fn()}
      />,
    );

    const cells = screen.getAllByRole("button", { name: /^(Change|Continuation)/ });
    // Bar starts land on beats 0 and 2 (times 0 and 2 at 60 BPM).
    expect(cells[0]).toHaveClass("is-bar-start");
    expect(cells[2]).toHaveClass("is-bar-start");
    expect(cells[1]).not.toHaveClass("is-bar-start");
    expect(container.querySelectorAll(".bar-line")).toHaveLength(0);
  });

  it("draws no bar markers when meter confidence is below the threshold", () => {
    const { container } = render(
      <ChordTimeline
        segments={[
          { start: 0, end: 4, chord: "C", confidence: 0.9 },
          { start: 4, end: 6, chord: "G", confidence: 0.8 },
        ]}
        currentTime={0}
        activeIndex={0}
        bpm={60}
        meter={{ signature: "4/4", confidence: 0.34, bar_times: [0, 1, 2, 3, 4, 5] }}
        editingIndex={null}
        saving={false}
        error={null}
        onEdit={vi.fn()}
        onCancel={vi.fn()}
        onChoose={vi.fn()}
      />,
    );

    expect(container.querySelectorAll(".beat-cell.is-bar-start")).toHaveLength(0);
  });

  it("draws no bar markers when the meter is missing", () => {
    const { container } = render(
      <ChordTimeline
        segments={[
          { start: 0, end: 4, chord: "C", confidence: 0.9 },
          { start: 4, end: 6, chord: "G", confidence: 0.8 },
        ]}
        currentTime={0}
        activeIndex={0}
        bpm={60}
        meter={null}
        editingIndex={null}
        saving={false}
        error={null}
        onEdit={vi.fn()}
        onCancel={vi.fn()}
        onChoose={vi.fn()}
      />,
    );

    expect(container.querySelectorAll(".beat-cell.is-bar-start")).toHaveLength(0);
  });

  it("highlights the active cell with a background class, not a moving overlay", () => {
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
    const { container, rerender } = render(<ChordTimeline {...props} currentTime={0} />);
    expect(container.querySelector(".beat-highlight")).toBeNull();
    const cells = container.querySelectorAll(".beat-cell");
    expect(cells[0]).toHaveClass("is-active");

    rerender(<ChordTimeline {...props} currentTime={1.25} />);
    expect(container.querySelectorAll(".beat-cell")[2]).toHaveClass("is-active");
    expect(cells[0]).not.toHaveClass("is-active");
  });
});
