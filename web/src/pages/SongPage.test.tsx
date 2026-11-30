import "@testing-library/jest-dom/vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MUSIC_FACTS } from "../components/LoadingBeat";
import type { SongResponse, Status } from "../types";
import SongPage from "./SongPage";

const mocks = vi.hoisted(() => ({
  getSong: vi.fn(),
  saveSegments: vi.fn(),
  fetch: vi.fn(),
}));

vi.mock("../api", () => ({
  api: { getSong: mocks.getSong, saveSegments: mocks.saveSegments },
}));

const songId = "a".repeat(32);

function song(status: Status, overrides: Partial<SongResponse> = {}): SongResponse {
  return {
    meta: {
      id: songId,
      title: "Kitchen Table",
      source: "upload",
      status,
      error: null,
      duration: 180,
    },
    analysis:
      status === "ready"
        ? {
            segments: [
              { start: 0, end: 2, chord: "C", confidence: 0.9 },
              { start: 2, end: 4, chord: "G", confidence: 0.8 },
            ],
            instrument: "guitar",
            model: "baseline",
            bpm: 120,
          }
        : null,
    status,
    ...overrides,
  };
}

function renderSong() {
  return render(
    <MemoryRouter initialEntries={["/song/" + songId]}>
      <SongPage />
    </MemoryRouter>,
  );
}

function block(chord: string, time: string) {
  return screen.getByRole("button", { name: `Change chord ${chord} at ${time}` });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

beforeEach(() => {
  vi.clearAllMocks();
  mocks.getSong.mockResolvedValue(song("ready"));
  mocks.saveSegments.mockResolvedValue({
    segments: [
      { start: 0, end: 2, chord: "G", confidence: 1 },
      { start: 2, end: 4, chord: "G", confidence: 0.8 },
    ],
    instrument: "guitar",
    model: "baseline",
    bpm: 120,
  });
  mocks.fetch.mockResolvedValue({
    ok: true,
    json: async () => [3, 2, 0, 0, 0, 3],
  });
  vi.stubGlobal("fetch", mocks.fetch);
});

describe("SongPage", () => {
  it("shows chord blocks and saves a corrected chord", async () => {
    renderSong();

    fireEvent.click(await screen.findByRole("button", { name: "Change chord C at 0:00" }));
    fireEvent.click(screen.getByRole("option", { name: "G" }));

    await waitFor(() => expect(mocks.saveSegments).toHaveBeenCalled());
    expect(mocks.saveSegments).toHaveBeenCalledWith(
      songId,
      expect.arrayContaining([expect.objectContaining({ start: 0, chord: "G" })]),
    );
    expect(await screen.findByRole("button", { name: "Change chord G at 0:00" })).toBeInTheDocument();
  });

  it("polls while queued, showing an animated beat and a music fact", async () => {
    vi.useFakeTimers();
    mocks.getSong
      .mockResolvedValueOnce(song("queued"))
      .mockResolvedValueOnce(song("ready"));

    renderSong();
    await act(async () => {
      await Promise.resolve();
    });
    expect(mocks.getSong).toHaveBeenCalledTimes(1);
    expect(screen.getByText("0%")).toBeInTheDocument();
    expect(screen.getByText(/starting analysis/i)).toBeInTheDocument();
    expect(screen.getByTestId("loading-beat")).toBeInTheDocument();
    expect(MUSIC_FACTS.some((fact) => screen.queryByText(`“${fact}”`) !== null)).toBe(true);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(mocks.getSong).toHaveBeenCalledTimes(2);
    expect(block("C", "0:00")).toBeInTheDocument();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(mocks.getSong).toHaveBeenCalledTimes(2);
  });

  it("shows an explicit not-found state for a 404 and does not retry", async () => {
    vi.useFakeTimers();
    mocks.getSong.mockRejectedValue(
      Object.assign(new Error("Song not found"), { status: 404 }),
    );

    renderSong();
    await act(async () => {
      await Promise.resolve();
    });

    expect(screen.getByText(/song not found/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /back to start/i })).toHaveAttribute("href", "/");
    expect(screen.queryByRole("button", { name: "Change chord C at 0:00" })).not.toBeInTheDocument();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(7000);
    });
    expect(mocks.getSong).toHaveBeenCalledTimes(1);
  });

  it("retries a transient poll failure and recovers", async () => {
    vi.useFakeTimers();
    mocks.getSong
      .mockRejectedValueOnce(new Error("connection reset"))
      .mockResolvedValueOnce(song("queued"))
      .mockResolvedValueOnce(song("ready"));

    renderSong();
    await act(async () => {
      await Promise.resolve();
    });
    expect(mocks.getSong).toHaveBeenCalledTimes(1);
    expect(screen.queryByText(/could not be opened/i)).not.toBeInTheDocument();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(mocks.getSong).toHaveBeenCalledTimes(2);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(mocks.getSong).toHaveBeenCalledTimes(3);
    expect(block("C", "0:00")).toBeInTheDocument();
  });

  it("gives up only after three bounded retries", async () => {
    vi.useFakeTimers();
    mocks.getSong.mockRejectedValue(new Error("server down"));

    renderSong();
    await act(async () => {
      await Promise.resolve();
    });
    expect(mocks.getSong).toHaveBeenCalledTimes(1);
    expect(screen.queryByText(/could not be opened/i)).not.toBeInTheDocument();

    for (const delay of [1000, 2000, 4000]) {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(delay);
      });
    }
    expect(mocks.getSong).toHaveBeenCalledTimes(4);
    expect(screen.getByText(/could not be opened/i)).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("server down");
  });

  it("shows percentage progress and the active stage instead of static analyzing text", async () => {
    mocks.getSong.mockResolvedValue({
      ...song("processing"),
      meta: { ...song("processing").meta, progress: 0.45, progress_stage: "Finding chords" },
    });

    renderSong();

    expect(await screen.findByText("45%")).toBeInTheDocument();
    expect(screen.getAllByText(/finding chords/i).length).toBeGreaterThan(0);
    expect(screen.queryByText(/preparing your song/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/reading the chords/i)).not.toBeInTheDocument();
  });

  it("uses one simplified chord representation in the timeline, caption and diagrams", async () => {
    const raw = [0, 0.5, 1].map((start) => ({ start, end: start + 0.5, chord: "Gmaj7", confidence: 0.2 }));
    mocks.getSong.mockResolvedValue({
      ...song("ready"),
      analysis: {
        ...song("ready").analysis!,
        segments: raw,
        match_strength: [0.2, 0.2, 0.2],
      },
    });

    renderSong();
    await screen.findByRole("button", { name: "Change chord GM7 at 0:00" });

    expect((await screen.findAllByText("GM7")).length).toBeGreaterThan(1);
    const timeline = screen.getByRole("group", { name: /chord timeline/i });
    expect(within(timeline).getByText("GM7")).toBeInTheDocument();
    expect(within(timeline).getAllByRole("button", { name: /^Change chord GM7 at/ })).toHaveLength(1);
    expect(within(timeline).getAllByRole("button", { name: /^Continuation of GM7/ })).toHaveLength(2);
    expect(screen.queryByText(/Gmaj7/)).not.toBeInTheDocument();
  });

  it("shows the stored error when analysis fails", async () => {
    mocks.getSong.mockResolvedValue({
      ...song("failed"),
      meta: { ...song("failed").meta, error: "model exploded" },
    });

    renderSong();

    expect(await screen.findByText(/model exploded/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /back to start/i })).toBeInTheDocument();
  });

  it("follows the audio playhead when the song seeks", async () => {
    const { container } = renderSong();
    const active = await screen.findByRole("button", { name: "Change chord C at 0:00" });
    expect(active).toHaveClass("is-active");

    const audio = container.querySelector("audio");
    expect(audio).toHaveAttribute("src", `/api/songs/${songId}/audio`);
    if (!audio) throw new Error("audio element missing");
    audio.currentTime = 2.5;
    fireEvent.timeUpdate(audio);
    // A real seek fires `seeked`; the timeline follows the audio clock from it.
    fireEvent.seeked(audio);

    expect(screen.getByRole("button", { name: "Continuation of G, beat 6" })).toHaveClass("is-active");
    expect(active).not.toHaveClass("is-active");
  });

  it("places the transport directly below the waveform stage", async () => {
    const { container } = renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });
    const stage = container.querySelector(".song-stage") as HTMLElement;
    const transport = container.querySelector(".transport") as HTMLElement;
    const rail = container.querySelector(".chord-rail") as HTMLElement;
    expect(stage).not.toBeNull();
    expect(transport).not.toBeNull();
    expect(rail).not.toBeNull();
    expect(stage.compareDocumentPosition(transport) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(transport.compareDocumentPosition(rail) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("shows a musical key instead of a transpose number", async () => {
    renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });
    const label = screen.getByTestId("key-label");
    expect(label).toHaveTextContent("C");
    expect(label).not.toHaveTextContent("0");

    fireEvent.click(screen.getByRole("button", { name: /transpose up/i }));
    expect(await screen.findByTestId("key-label")).toHaveTextContent("C#");
  });

  it("shows the detected meter beside the BPM and omits it without evidence", async () => {
    mocks.getSong.mockResolvedValue({
      ...song("ready"),
      analysis: { ...song("ready").analysis!, meter: { signature: "4/4", confidence: 0.8, bar_times: [0, 2] } },
    });

    renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });

    expect(screen.getAllByText(/BPM/).some((node) => node.textContent?.includes("120"))).toBe(true);
    expect(screen.getAllByText("4/4").length).toBeGreaterThan(0);
    expect(screen.getByTestId("detected-meter")).toHaveTextContent("4/4");
  });

  it("treats low-confidence meter as absent in the header, badge and bar markers", async () => {
    mocks.getSong.mockResolvedValue({
      ...song("ready"),
      analysis: {
        ...song("ready").analysis!,
        meter: { signature: "6/8", confidence: 0.2, bar_times: [0, 2, 4] },
      },
    });

    const { container } = renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });

    expect(screen.queryByText("6/8")).not.toBeInTheDocument();
    expect(screen.queryByTestId("detected-meter")).not.toBeInTheDocument();
    expect(container.querySelectorAll(".beat-cell.is-bar-start")).toHaveLength(0);
  });

  it("omits the meter signature when the analysis has no meter", async () => {
    renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });

    expect(screen.queryByText(/4\/4/)).not.toBeInTheDocument();
  });

  it("switches displayed chord labels to Roman numerals from the detected key", async () => {
    mocks.getSong.mockResolvedValue({
      ...song("ready"),
      analysis: { ...song("ready").analysis!, key: "C" },
    });

    renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });

    fireEvent.click(screen.getByRole("button", { name: /roman/i }));

    expect((await screen.findAllByText("I")).length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("tab", { name: "Grid" }));
    expect(within(screen.getByRole("group", { name: /chord grid/i })).getAllByText("I").length).toBeGreaterThan(0);
    // Numerals are labels only; the editable timeline still uses stored symbols.
    expect(screen.queryByRole("button", { name: "Change chord I at 0:00" })).not.toBeInTheDocument();
  });

  it("keeps Roman numerals on the stored chords after transpose and capo", async () => {
    mocks.getSong.mockResolvedValue({
      ...song("ready"),
      analysis: { ...song("ready").analysis!, key: "C" },
    });

    renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });
    fireEvent.click(screen.getByRole("button", { name: /transpose up/i }));
    fireEvent.click(screen.getByRole("tab", { name: "Capo" }));
    fireEvent.click(screen.getByRole("button", { name: /capo up/i }));
    expect(await screen.findByRole("button", { name: "Change chord D at 0:00" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /roman/i }));

    // The sounding symbol moved C -> D, but the degree still names stored C.
    fireEvent.click(screen.getByRole("tab", { name: "Grid" }));
    const grid = screen.getByRole("group", { name: /chord grid/i });
    expect(grid).toHaveTextContent("I");
    expect(grid).toHaveTextContent("V");
  });

  it("writes the underlying chord symbol when a Roman-view edit is saved", async () => {
    mocks.getSong.mockResolvedValue({
      ...song("ready"),
      analysis: { ...song("ready").analysis!, key: "C" },
    });

    renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });
    fireEvent.click(screen.getByRole("button", { name: /roman/i }));

    // A numeral is rendered in the stage, but the timeline edit targets the stored chord.
    expect(screen.getAllByText("I").length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: "Change chord C at 0:00" }));
    expect(screen.getByText(/replace c at 0:00/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("option", { name: "G" }));

    await waitFor(() => expect(mocks.saveSegments).toHaveBeenCalled());
    const savedSegments = mocks.saveSegments.mock.calls[0][1] as Array<{ chord: string }>;
    expect(savedSegments).toEqual(
      expect.arrayContaining([expect.objectContaining({ start: 0, chord: "G" })]),
    );
    expect(savedSegments.every((segment) => segment.chord !== "I")).toBe(true);
  });

  it("transposes chords and applies the capo on top", async () => {
    renderSong();
    expect(await screen.findByRole("button", { name: "Change chord C at 0:00" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /transpose up/i }));
    expect(await screen.findByRole("button", { name: "Change chord C# at 0:00" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Capo" }));
    fireEvent.click(screen.getByRole("button", { name: /capo up/i }));
    expect(await screen.findByRole("button", { name: "Change chord D at 0:00" })).toBeInTheDocument();
  });

  it("keeps timeline, caption and diagrams in the same key after capo changes", async () => {
    renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });

    fireEvent.click(screen.getByRole("tab", { name: "Capo" }));
    fireEvent.click(screen.getByRole("button", { name: /capo up/i }));

    expect(await screen.findByRole("button", { name: "Change chord C# at 0:00" })).toBeInTheDocument();
    expect((await screen.findAllByText("C#")).length).toBeGreaterThan(1);
    fireEvent.click(screen.getByRole("tab", { name: "Chords" }));
    // Capo changes the sounding chord but the fingering stays at the lower shape.
    const trio = (await screen.findAllByRole("img", { name: /fretboard diagram for c/i }))[0];
    expect(trio).toBeInTheDocument();
  });

  it("does not change chord labels when playback speed changes", async () => {
    renderSong();
    const before = await screen.findAllByRole("button", { name: /^Change chord/ });
    const labels = before.map((item) => item.textContent);

    fireEvent.click(screen.getByRole("button", { name: /playback speed/i }));

    const after = screen.getAllByRole("button", { name: /^Change chord/ });
    expect(after.map((item) => item.textContent)).toEqual(labels);
  });

  it("shows the next bar and a reachable fingering in the bottom panel", async () => {
    const { container } = renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });

    expect(container.querySelectorAll(".bar-cell.is-next-bar").length).toBeGreaterThan(0);
    const bottom = container.querySelector(".console-bottom") as HTMLElement;
    expect(within(bottom).getByRole("group", { name: /chord complexity/i })).toBeInTheDocument();
    expect(within(bottom).getAllByRole("img", { name: /fretboard diagram for c/i }).length).toBeGreaterThan(0);
  });

  it("keeps the key readout consistent with the grid spelling", async () => {
    mocks.getSong.mockResolvedValue({
      ...song("ready"),
      analysis: {
        ...song("ready").analysis!,
        key: "D#",
        segments: [{ start: 0, end: 2, chord: "D#maj7", confidence: 0.9 }],
      },
    });
    renderSong();
    expect(await screen.findByRole("button", { name: "Change chord EbM7 at 0:00" })).toBeInTheDocument();
    expect(screen.getByTestId("key-label")).toHaveTextContent("Eb");
  });

  it("does not jump pitch when switching between Chord and Capo tabs", async () => {
    renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });
    fireEvent.click(screen.getByRole("button", { name: /transpose up/i }));
    expect(await screen.findByTestId("key-label")).toHaveTextContent("C#");
    fireEvent.click(screen.getByRole("tab", { name: "Capo" }));
    expect(screen.getByTestId("key-label")).toHaveTextContent("C#");
    fireEvent.click(screen.getByRole("button", { name: /capo up/i }));
    expect(screen.getByTestId("key-label")).toHaveTextContent("D");
  });

  it("moves the active bar cell and aria-current after a seek across a bar", async () => {
    const { container } = renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });
    const first = container.querySelector(".bar-cell.is-active") as HTMLElement;
    expect(first).toHaveAttribute("aria-current", "step");

    const audio = container.querySelector("audio");
    if (!audio) throw new Error("audio element missing");
    audio.currentTime = 2.5;
    fireEvent.timeUpdate(audio);
    const active = container.querySelector(".bar-cell.is-active") as HTMLElement;
    expect(active.textContent).toBe("G");
    expect(active).toHaveAttribute("aria-current", "step");
  });

  it("shows a bar-numbered chord console with a bottom panel", async () => {
    const { container } = renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });

    expect(screen.getByRole("group", { name: /chord console/i })).toBeInTheDocument();
    const rows = container.querySelectorAll(".bar-row");
    expect(rows.length).toBeGreaterThan(0);
    expect(rows[0].querySelector(".bar-number")).toHaveTextContent("0");
    const grid = screen.getByRole("group", { name: /chord grid/i });
    expect(grid.querySelector('.bar-cell.is-active')).toBeInTheDocument();
    const bottom = container.querySelector(".console-bottom");
    expect(bottom).not.toBeNull();
    expect(within(bottom as HTMLElement).getByRole("group", { name: /chord timeline/i })).toBeInTheDocument();
  });

  it("switches between the wave, grid and chord views", async () => {
    renderSong();
    expect(await screen.findByRole("button", { name: "Change chord C at 0:00" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Grid" }));
    expect(screen.getByRole("tab", { name: "Grid" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("group", { name: /chord grid/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Chords" }));
    expect(screen.getAllByRole("img", { name: /fretboard diagram for c/i }).length).toBeGreaterThan(0);
    expect(screen.queryByRole("group", { name: /chord grid/i })).not.toBeInTheDocument();
  });

  it("drops the diagram row and shows previous/current/next only in the Chords tab", async () => {
    const { container } = renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });
    expect(container.querySelector(".diagram-strip")).toBeNull();

    fireEvent.click(screen.getByRole("tab", { name: "Chords" }));
    expect(container.querySelectorAll(".trio-slot")).toHaveLength(3);
    expect(container.querySelector(".trio-slot.is-active")).toHaveTextContent("C");
  });

  it("draws the active chord's fingering from the theory route", async () => {
    renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });
    fireEvent.click(screen.getByRole("tab", { name: "Chords" }));

    await waitFor(() =>
      expect(mocks.fetch).toHaveBeenCalledWith("/api/theory/voicing?chord=C"),
    );
    expect(screen.getAllByRole("img", { name: /fretboard diagram for c/i }).length).toBeGreaterThan(0);
  });

  it("marks every instrument except acoustic guitar as coming later", async () => {
    renderSong();

    expect(await screen.findByRole("button", { name: "Change chord C at 0:00" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /acoustic guitar/i })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getAllByRole("button", { name: /coming later/i })).toHaveLength(5);
  });

  it("renames Key to Transpose and shows detected key as a separate read-only badge", async () => {
    mocks.getSong.mockResolvedValue({
      ...song("ready"),
      analysis: { ...song("ready").analysis!, key: "Am" },
    });

    renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });

    expect(screen.getByText("Transpose")).toBeInTheDocument();
    expect(screen.queryByText("Key")).not.toBeInTheDocument();
    expect(screen.getByTestId("detected-key")).toHaveTextContent("Am");

    fireEvent.click(screen.getByRole("button", { name: /transpose up/i }));
    expect(screen.getByTestId("detected-key")).toHaveTextContent("Am");
    expect(screen.getByTestId("key-label")).toHaveTextContent("Bbm");
  });

  it("maps chords by display mode from the one stored analysis", async () => {
    mocks.getSong.mockResolvedValue({
      ...song("ready"),
      analysis: {
        ...song("ready").analysis!,
        segments: [{ start: 0, end: 2, chord: "Cmaj7", confidence: 0.9 }],
        key_regions: [{ start: 0, end: 10, key: "C", confidence: 0.9 }],
        match_strength: [0.75],
      },
    });

    renderSong();
    await screen.findByRole("button", { name: "Change chord CM7 at 0:00" });
    expect(screen.getByText(/simplified for basic/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Precise" }));
    expect(await screen.findByRole("button", { name: "Change chord Cmaj7 at 0:00" })).toBeInTheDocument();
    expect(screen.queryByText(/simplified for/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Basic" }));
    expect(await screen.findByRole("button", { name: "Change chord CM7 at 0:00" })).toBeInTheDocument();
    expect(mocks.getSong).toHaveBeenCalledTimes(1);
  });

  it("keeps canonical flat spellings in Basic with no transposition", async () => {
    mocks.getSong.mockResolvedValue({
      ...song("ready"),
      analysis: {
        ...song("ready").analysis!,
        segments: [{ start: 0, end: 2, chord: "D#maj7", confidence: 0.9 }],
        key_regions: null,
        match_strength: [0.9],
      },
    });

    renderSong();
    expect(await screen.findByRole("button", { name: "Change chord EbM7 at 0:00" })).toBeInTheDocument();
  });

  it("shows bounded match strength and advanced evidence for the active chord", async () => {
    mocks.getSong.mockResolvedValue({
      ...song("ready"),
      analysis: {
        ...song("ready").analysis!,
        key: "C",
        segments: [
          { start: 0, end: 2, chord: "C", confidence: 0.9 },
          { start: 2, end: 4, chord: "Fm", confidence: 0.8, bass: "Ab" },
          { start: 4, end: 6, chord: "G", confidence: 0.7 },
        ],
        key_regions: [
          { start: 0, end: 3, key: "C", confidence: 0.8 },
          { start: 3, end: 6, key: "G", confidence: 0.7 },
        ],
        match_strength: [0.9, 0.62, 0.41],
      },
    });

    const { container } = renderSong();
    await screen.findByRole("button", { name: "Change chord C at 0:00" });
    expect(screen.getByTestId("match-strength")).toHaveTextContent("0.90");

    fireEvent.click(screen.getByRole("button", { name: "Precise" }));
    const audio = container.querySelector("audio");
    if (!audio) throw new Error("audio element missing");
    audio.currentTime = 2.5;
    fireEvent.timeUpdate(audio);

    expect(screen.getByTestId("match-strength")).toHaveTextContent("0.62");
    expect(screen.getByText("Borrowed chord")).toBeInTheDocument();
    expect(screen.getByText("Inversion Ab")).toBeInTheDocument();
    expect(screen.getByTestId("match-strength")).not.toHaveTextContent("%");

    fireEvent.click(screen.getByRole("button", { name: /transpose up/i }));
    expect(screen.getByText("Inversion A")).toBeInTheDocument();

    audio.currentTime = 4.5;
    fireEvent.timeUpdate(audio);
    expect(screen.getByTestId("match-strength")).toHaveTextContent("0.41");
    expect(screen.getByText("Key change")).toBeInTheDocument();
  });
});
