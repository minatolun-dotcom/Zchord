import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import LocalPage from "./LocalPage";
import { setNativeRecorderPlugin } from "./nativeRecorder";

class FakeWorker {
  onmessage: ((event: MessageEvent) => void) | null = null;
  postMessage() {
    this.onmessage?.({
      data: {
        type: "result",
        segments: [{ start: 0, end: 2, chord: "C", confidence: 0 }],
        beats: [0, 0.5, 1, 1.5],
        bpm: 120,
        key: "C",
        meter: "4/4",
      },
    } as MessageEvent);
  }
  terminate() {}
}

beforeEach(() => {
  const store = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    clear: () => store.clear(),
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => void store.set(k, v),
  });
  vi.stubGlobal("Worker", FakeWorker);
  vi.stubGlobal("fetch", vi.fn());
  vi.stubGlobal(
    "AudioContext",
    class {
      sampleRate = 16000;
      async decodeAudioData() {
        return {
          sampleRate: 16000,
          duration: 22,
          getChannelData: () => new Float32Array(1600).fill(0.1),
        };
      }
    },
  );
  Object.defineProperty(URL, "createObjectURL", { value: () => "blob:local", configurable: true });
});

afterEach(() => {
  cleanup();
  setNativeRecorderPlugin(null);
  vi.unstubAllGlobals();
});

describe("LocalPage", () => {
  it("analyses an uploaded file without any API request", async () => {
    render(<LocalPage />);
    const input = screen.getByLabelText("Choose an audio file");
    const file = new File([new Uint8Array(16)], "song.wav", { type: "audio/wav" });
    Object.defineProperty(file, "arrayBuffer", {
      value: async () => new ArrayBuffer(16),
    });
    fireEvent.change(input, { target: { files: [file] } });
    expect(await screen.findByRole("button", { name: /^Change chord C at 0:00/ })).toBeInTheDocument();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("shows the decoded audio duration in the player", async () => {
    render(<LocalPage />);
    const input = screen.getByLabelText("Choose an audio file");
    const file = new File([new Uint8Array(16)], "song.wav", { type: "audio/wav" });
    Object.defineProperty(file, "arrayBuffer", { value: async () => new ArrayBuffer(16) });
    fireEvent.change(input, { target: { files: [file] } });
    expect(await screen.findByText("0:00 / 0:22")).toBeInTheDocument();
  });

  it("shows a clear error when microphone access is denied", async () => {
    vi.stubGlobal("navigator", {
      mediaDevices: {
        getUserMedia: vi.fn().mockRejectedValue(new DOMException("denied", "NotAllowedError")),
      },
    });
    render(<LocalPage />);
    fireEvent.click(screen.getByRole("button", { name: /record from microphone/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/microphone access was denied/i);
  });

  it("shows a clear error when native mic permission is denied", async () => {
    // WebView mic fails (no mediaDevices in jsdom); native plugin rejects with PERMISSION_DENIED.
    const denial = Object.assign(new Error("Microphone permission denied"), { code: "PERMISSION_DENIED" });
    setNativeRecorderPlugin({
      start: vi.fn().mockRejectedValue(denial),
      stop: vi.fn(),
    });
    render(<LocalPage />);
    fireEvent.click(screen.getByRole("button", { name: /record from microphone/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/microphone access was denied/i);
  });
});
