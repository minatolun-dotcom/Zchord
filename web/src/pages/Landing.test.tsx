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

function renderLanding() {
  return render(
    <MemoryRouter>
      <Landing />
    </MemoryRouter>,
  );
}

describe("Landing", () => {
  it("keeps the app name visible next to its mark", () => {
    renderLanding();
    expect(screen.getByRole("link", { name: /zchord home/i })).toHaveTextContent("zchord");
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

  it("uploads a chosen audio file and navigates", async () => {
    renderLanding();

    const file = new File(["fake audio"], "song.mp3", { type: "audio/mpeg" });
    fireEvent.change(screen.getByLabelText(/upload audio file/i), {
      target: { files: [file] },
    });

    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith(`/song/${uploadId}`));
    expect(mocks.uploadFile).toHaveBeenCalledWith(file);
  });

  it("keeps the rights notice with the search controls, not the upload control", () => {
    const { container } = renderLanding();

    const consoleArea = container.querySelector(".landing-console");
    expect(consoleArea).not.toBeNull();
    const area = within(consoleArea as HTMLElement);
    const notice = area.getByText(/rights to use/i);
    expect(notice).toBeInTheDocument();
    expect(area.getByPlaceholderText(/search a song or paste/i)).toBeInTheDocument();
    expect(area.getByRole("button", { name: /find on youtube/i })).toBeInTheDocument();

    const upload = container.querySelector(".upload-zone");
    expect(upload).not.toContainElement(notice);
  });
});
