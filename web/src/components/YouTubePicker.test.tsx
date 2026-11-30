import "@testing-library/jest-dom/vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { createRef } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import YouTubePicker from "./YouTubePicker";
import type { SearchResult } from "../types";

const mocks = vi.hoisted(() => ({ searchYoutube: vi.fn() }));

vi.mock("../api", () => ({
  api: { searchYoutube: mocks.searchYoutube },
}));

function result(title: string): SearchResult {
  return {
    id: title.toLowerCase().replaceAll(" ", "-"),
    title,
    channel: "Band",
    duration: 183,
    thumbnail: "",
    url: "https://youtu.be/abc",
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

beforeEach(() => {
  vi.clearAllMocks();
});

function renderPicker() {
  const onSelect = vi.fn();
  const onClose = vi.fn();
  const triggerRef = createRef<HTMLButtonElement>();
  render(
    <YouTubePicker
      initialQuery="acoustic guitar"
      triggerRef={triggerRef}
      onSelect={onSelect}
      onClose={onClose}
    />,
  );
  return { onSelect, onClose };
}

describe("YouTubePicker", () => {
  it("labels the automatic starter query as a suggestion in the UI", async () => {
    mocks.searchYoutube.mockResolvedValue([result("Song")]);
    renderPicker();

    expect(await screen.findByText("Song")).toBeInTheDocument();
    expect(screen.getByText(/suggested query/i)).toHaveTextContent("acoustic guitar");
    expect(mocks.searchYoutube).toHaveBeenCalledWith("acoustic guitar");
  });

  it("does not auto-search a pasted link in the picker input", async () => {
    vi.useFakeTimers();
    mocks.searchYoutube.mockResolvedValue([result("Song")]);
    renderPicker();
    await act(async () => {
      vi.advanceTimersByTime(10);
    });
    fireEvent.change(screen.getByPlaceholderText(/song or artist/i), {
      target: { value: "https://youtu.be/abc" },
    });
    await act(async () => {
      vi.advanceTimersByTime(600);
    });
    expect(mocks.searchYoutube).toHaveBeenCalledTimes(1);
  });

  it("re-searches automatically while typing in the picker", async () => {
    vi.useFakeTimers();
    mocks.searchYoutube.mockResolvedValue([result("Song")]);
    renderPicker();
    await act(async () => {
      vi.advanceTimersByTime(10);
    });
    expect(mocks.searchYoutube).toHaveBeenCalledTimes(1);

    fireEvent.change(screen.getByPlaceholderText(/song or artist/i), {
      target: { value: "new query" },
    });
    await act(async () => {
      vi.advanceTimersByTime(450);
    });
    expect(mocks.searchYoutube).toHaveBeenNthCalledWith(2, "new query");
  });

  it("ignores a slower earlier response after a newer submission", async () => {
    const starter = deferred<SearchResult[]>();
    const newer = deferred<SearchResult[]>();
    mocks.searchYoutube
      .mockReturnValueOnce(starter.promise)
      .mockReturnValueOnce(newer.promise);
    renderPicker();

    fireEvent.change(screen.getByPlaceholderText(/song or artist/i), {
      target: { value: "newer query" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(mocks.searchYoutube).toHaveBeenNthCalledWith(2, "newer query");

    await act(async () => {
      newer.resolve([result("New Song")]);
    });
    expect(await screen.findByText("New Song")).toBeInTheDocument();

    await act(async () => {
      starter.resolve([result("Old Song")]);
    });

    expect(screen.queryByText("Old Song")).not.toBeInTheDocument();
    expect(screen.getByText("New Song")).toBeInTheDocument();
    expect(screen.getByText(/results for/i)).toHaveTextContent("newer query");
  });

  it("stops calling the starter query a suggestion once the user searches", async () => {
    mocks.searchYoutube.mockResolvedValue([result("Song")]);
    renderPicker();
    expect(await screen.findByText("Song")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/song or artist/i), {
      target: { value: "jazz" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByText("Song")).toBeInTheDocument();

    expect(screen.queryByText(/suggested query/i)).not.toBeInTheDocument();
    expect(screen.getByText(/results for/i)).toHaveTextContent("jazz");
  });
});
