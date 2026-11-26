import "@testing-library/jest-dom/vitest";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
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

    fireEvent.click(await screen.findByText("0:00 C"));
    fireEvent.click(screen.getByRole("option", { name: "G" }));

    await waitFor(() => expect(mocks.saveSegments).toHaveBeenCalled());
    expect(mocks.saveSegments).toHaveBeenCalledWith(
      songId,
      expect.arrayContaining([expect.objectContaining({ start: 0, chord: "G" })]),
    );
    expect(await screen.findByText("0:00 G")).toBeInTheDocument();
  });

  it("polls while queued and stops once the job is ready", async () => {
    vi.useFakeTimers();
    mocks.getSong
      .mockResolvedValueOnce(song("queued"))
      .mockResolvedValueOnce(song("ready"));

    renderSong();
    await act(async () => {
      await Promise.resolve();
    });
    expect(mocks.getSong).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/preparing your song/i)).toBeInTheDocument();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(mocks.getSong).toHaveBeenCalledTimes(2);
    expect(screen.getByText("0:00 C")).toBeInTheDocument();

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
    expect(screen.getByRole("link", { name: /back to start/i })).toHaveAttribute(
      "href",
      "/",
    );
    expect(screen.queryByText(/0:00 C/i)).not.toBeInTheDocument();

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
    expect(screen.getByText("0:00 C")).toBeInTheDocument();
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
    const block = await screen.findByText("0:00 C");
    expect(block).toHaveClass("is-active");

    const audio = container.querySelector("audio");
    expect(audio).toHaveAttribute(
      "src",
      `/api/songs/${songId}/audio`,
    );
    if (!audio) throw new Error("audio element missing");
    audio.currentTime = 2.5;
    fireEvent.timeUpdate(audio);

    expect(screen.getByText("0:02 G")).toHaveClass("is-active");
    expect(block).not.toHaveClass("is-active");
  });

  it("draws the active chord's fingering from the theory route", async () => {
    renderSong();

    expect(await screen.findByText("3 2 0 0 0 3")).toBeInTheDocument();
    expect(mocks.fetch).toHaveBeenCalledWith("/api/theory/voicing?chord=C");
    expect(screen.getByRole("img", { name: /fretboard diagram for c/i })).toBeInTheDocument();
  });

  it("switches between the wave, grid and chord views", async () => {
    renderSong();
    expect(await screen.findByText("0:00 C")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Grid" }));
    expect(screen.getByRole("tab", { name: "Grid" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("group", { name: /chord grid/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Chords" }));
    expect(screen.getAllByRole("img", { name: /fretboard diagram for c/i }).length).toBeGreaterThan(0);
    expect(screen.queryByRole("group", { name: /chord grid/i })).not.toBeInTheDocument();
  });

  it("marks every instrument except acoustic guitar as coming later", async () => {
    renderSong();

    expect(await screen.findByText("0:00 C")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /acoustic guitar/i })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getAllByRole("button", { name: /coming later/i })).toHaveLength(5);
  });
});
