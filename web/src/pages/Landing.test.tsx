import "@testing-library/jest-dom/vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Landing from "./Landing";

const mocks = vi.hoisted(() => ({
  navigate: vi.fn(),
  searchYoutube: vi.fn(),
  analyzeYoutube: vi.fn(),
  uploadFile: vi.fn(),
}));

vi.mock("react-router-dom", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-router-dom")>();
  return { ...actual, useNavigate: () => mocks.navigate };
});

vi.mock("../api", () => ({
  api: {
    searchYoutube: mocks.searchYoutube,
    analyzeYoutube: mocks.analyzeYoutube,
    uploadFile: mocks.uploadFile,
    getSong: vi.fn(),
  },
}));

const songId = "a".repeat(32);
const uploadId = "b".repeat(32);

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

beforeEach(() => {
  vi.clearAllMocks();
  mocks.searchYoutube.mockResolvedValue([
    { id: "abc", title: "Song", channel: "Band", duration: 183, thumbnail: "", url: "https://youtu.be/abc" },
  ]);
  mocks.analyzeYoutube.mockResolvedValue({ id: songId, status: "queued" });
  mocks.uploadFile.mockResolvedValue({ id: uploadId, status: "queued" });
});

function renderLanding() {
  return render(<MemoryRouter><Landing /></MemoryRouter>);
}

describe("Landing", () => {
  it("centres the app name above the controls and drops the header", () => {
    renderLanding();
    const title = screen.getByRole("heading", { name: "zchord" });
    expect(title).toBeInTheDocument();
    expect(title.querySelector("svg.brand-mark")).not.toBeNull();
    expect(screen.queryByRole("link", { name: /zchord home/i })).not.toBeInTheDocument();
  });

  it("keeps icon-only upload and find buttons side by side in the search box", () => {
    renderLanding();
    const form = screen.getByRole("search");
    const upload = within(form).getByRole("button", { name: /upload audio file/i });
    const find = within(form).getByRole("button", { name: /find on youtube/i });
    expect(upload).toBeInTheDocument();
    expect(find.textContent).toBe("");
    expect(form.contains(upload)).toBe(true);
    expect(form.contains(find)).toBe(true);
  });

  it("searches YouTube automatically as the user types a song name", async () => {
    vi.useFakeTimers();
    renderLanding();
    fireEvent.change(screen.getByPlaceholderText(/search a song or paste/i), {
      target: { value: "dark" },
    });
    await act(async () => {
      vi.advanceTimersByTime(450);
    });
    expect(mocks.searchYoutube).toHaveBeenCalledWith("dark");
    expect(screen.getByRole("dialog", { name: /find on youtube/i })).toBeInTheDocument();
  });

  it("does not fire live searches for a pasted link", async () => {
    vi.useFakeTimers();
    renderLanding();
    fireEvent.change(screen.getByPlaceholderText(/search a song or paste/i), {
      target: { value: "https://youtu.be/abc" },
    });
    await act(async () => {
      vi.advanceTimersByTime(1000);
    });
    expect(mocks.searchYoutube).not.toHaveBeenCalled();
  });

  it("searches a song name and navigates when a result is picked", async () => {
    renderLanding();

    fireEvent.change(screen.getByPlaceholderText(/search a song or paste/i), {
      target: { value: "Song by Band" },
    });
    fireEvent.click(screen.getByRole("button", { name: /find on youtube/i }));

    await waitFor(() => expect(mocks.searchYoutube).toHaveBeenCalledWith("Song by Band"));
    fireEvent.click(await screen.findByText("Song"));

    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith(`/song/${songId}`));
    expect(mocks.analyzeYoutube).toHaveBeenCalledWith("https://youtu.be/abc");
  });

  it("analyzes a pasted YouTube link from the same search box", async () => {
    renderLanding();
    fireEvent.change(screen.getByPlaceholderText(/search a song or paste/i), {
      target: { value: "https://youtu.be/xyz" },
    });
    fireEvent.click(screen.getByRole("button", { name: /find on youtube/i }));

    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith(`/song/${songId}`));
    expect(mocks.analyzeYoutube).toHaveBeenCalledWith("https://youtu.be/xyz");
  });

  it("shows the result thumbnail in the picker", async () => {
    mocks.searchYoutube.mockResolvedValue([
      { id: "abc", title: "Song", channel: "Band", duration: 183, thumbnail: "https://i.ytimg.com/vi/abc/hqdefault.jpg", url: "https://youtu.be/abc" },
    ]);
    const { container } = renderLanding();
    fireEvent.change(screen.getByPlaceholderText(/search a song or paste/i), {
      target: { value: "Song" },
    });
    fireEvent.click(screen.getByRole("button", { name: /find on youtube/i }));

    const thumb = await waitFor(() => {
      const found = container.querySelector<HTMLImageElement>(".result-thumb");
      expect(found).not.toBeNull();
      return found!;
    });
    expect(thumb.tagName).toBe("IMG");
    expect(thumb).toHaveAttribute("src", "https://i.ytimg.com/vi/abc/hqdefault.jpg");
  });

  it("never shows analyzing progress on the homepage", async () => {
    let resolveAnalysis!: (value: { id: string; status: string }) => void;
    mocks.analyzeYoutube.mockReturnValue(
      new Promise((resolve) => { resolveAnalysis = resolve; }),
    );
    renderLanding();
    fireEvent.change(screen.getByPlaceholderText(/search a song or paste/i), {
      target: { value: "https://youtu.be/pending" },
    });
    fireEvent.click(screen.getByRole("button", { name: /find on youtube/i }));

    expect(screen.queryByText(/starting analysis/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    resolveAnalysis({ id: songId, status: "queued" });
    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith(`/song/${songId}`));
  });

  it("uploads a chosen audio file and navigates", async () => {
    const { container } = renderLanding();
    const file = new File(["fake audio"], "song.mp3", { type: "audio/mpeg" });
    const input = container.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [file] } });

    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith(`/song/${uploadId}`));
    expect(mocks.uploadFile).toHaveBeenCalledWith(file);
  });

  it("keeps the rights notice with the search controls, not the upload control", () => {
    const { container } = renderLanding();
    const consoleArea = container.querySelector(".landing-console") as HTMLElement;
    const area = within(consoleArea);
    expect(area.getByText(/rights to use/i)).toBeInTheDocument();
    expect(area.getByPlaceholderText(/search a song or paste/i)).toBeInTheDocument();
    expect(area.getByRole("button", { name: /find on youtube/i })).toBeInTheDocument();
    expect(consoleArea.querySelector(".upload-zone")).toBeNull();
  });
});
