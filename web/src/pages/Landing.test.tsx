import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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

afterEach(cleanup);

beforeEach(() => {
  vi.clearAllMocks();
  mocks.searchYoutube.mockResolvedValue([
    {
      id: "abc",
      title: "Song",
      channel: "Band",
      duration: 183,
      thumbnail: "",
      url: "https://youtu.be/abc",
    },
  ]);
  mocks.analyzeYoutube.mockResolvedValue({ id: songId, status: "queued" });
  mocks.uploadFile.mockResolvedValue({ id: uploadId, status: "queued" });
});

describe("Landing", () => {
  it("keeps paste-link next to Find on YouTube and navigates on selection", async () => {
    render(
      <MemoryRouter>
        <Landing />
      </MemoryRouter>,
    );

    expect(screen.getByPlaceholderText(/youtube link/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /find on youtube/i }));
    fireEvent.click(await screen.findByText("Song"));

    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith(`/song/${songId}`));
    expect(mocks.analyzeYoutube).toHaveBeenCalledWith("https://youtu.be/abc");
  });

  it("analyzes a pasted YouTube link and navigates", async () => {
    render(
      <MemoryRouter>
        <Landing />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByPlaceholderText(/youtube link/i), {
      target: { value: "https://youtu.be/xyz" },
    });
    fireEvent.click(screen.getByRole("button", { name: /analyze link/i }));

    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith(`/song/${songId}`));
    expect(mocks.analyzeYoutube).toHaveBeenCalledWith("https://youtu.be/xyz");
  });

  it("uploads a chosen audio file and navigates", async () => {
    render(
      <MemoryRouter>
        <Landing />
      </MemoryRouter>,
    );

    const file = new File(["fake audio"], "song.mp3", { type: "audio/mpeg" });
    fireEvent.change(screen.getByLabelText(/choose an audio file/i), {
      target: { files: [file] },
    });

    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith(`/song/${uploadId}`));
    expect(mocks.uploadFile).toHaveBeenCalledWith(file);
  });

  it("shows a rights notice inside the YouTube card, beside its controls", () => {
    const { container } = render(
      <MemoryRouter>
        <Landing />
      </MemoryRouter>,
    );

    const youtubeCard = container.querySelector(".source-card--youtube");
    expect(youtubeCard).not.toBeNull();
    const card = within(youtubeCard as HTMLElement);

    const notice = card.getByText(/rights to use/i);
    expect(notice).toBeInTheDocument();
    expect(card.getByPlaceholderText(/youtube link/i)).toBeInTheDocument();
    const youtubeButton = card.getByRole("button", { name: /find on youtube/i });
    expect(youtubeButton).toBeInTheDocument();

    const controls = youtubeButton.closest(".youtube-controls");
    expect(controls).not.toBeNull();
    expect(notice.previousElementSibling).toBe(controls);

    const fileCard = container.querySelector(".source-card--file");
    expect(fileCard).not.toContainElement(notice);
  });
});
