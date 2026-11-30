import "@testing-library/jest-dom/vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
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
          numberOfChannels: 1,
          length: 1600,
          getChannelData: () => new Float32Array(1600).fill(0.1),
        };
      }
      async close() {}
    },
  );
  Object.defineProperty(URL, "createObjectURL", { value: () => "blob:local", configurable: true });
  Object.defineProperty(URL, "revokeObjectURL", { value: () => {}, configurable: true });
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
  it("restores saved corrections on mount", async () => {
    const saved = {
      id: "browser-local",
      title: "Browser analysis",
      createdAt: 1,
      segments: [{ start: 0, end: 2, chord: "G", confidence: 1 }],
    };
    localStorage.setItem("zchord-local:browser-local", JSON.stringify(saved));
    render(<LocalPage />);
    expect(await screen.findByRole("button", { name: /^Change chord G at 0:00/ })).toBeInTheDocument();
  });

  it("merges saved corrections into newly analysed segments by nearest start time", async () => {
    const saved = {
      id: "browser-local",
      title: "Browser analysis",
      createdAt: 1,
      segments: [{ start: 0.1, end: 2, chord: "G", confidence: 1 }],
    };
    localStorage.setItem("zchord-local:browser-local", JSON.stringify(saved));
    render(<LocalPage />);
    // restored saved correction first
    expect(await screen.findByRole("button", { name: /^Change chord G at 0:00/ })).toBeInTheDocument();
    // newly analysed raw model chord must not overwrite the corrected chord
    const input = screen.getByLabelText("Choose an audio file");
    const file = new File([new Uint8Array(16)], "song.wav", { type: "audio/wav" });
    Object.defineProperty(file, "arrayBuffer", { value: async () => new ArrayBuffer(16) });
    fireEvent.change(input, { target: { files: [file] } });
    // FakeWorker emits a raw "C" at start 0; saved corrected "G" at start 0.1 wins.
    expect(await screen.findByRole("button", { name: /^Change chord G at 0:00/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Change chord C at 0:00/ })).not.toBeInTheDocument();
  });

  it("downmixes 2-channel audio to mono and closes the AudioContext", async () => {
    const close = vi.fn(async () => {});
    const left = new Float32Array([1, 0, 1, 0]);
    const right = new Float32Array([0, 1, 0, 1]);
    let postedAudio: Float32Array | null = null;
    class CaptureWorker {
      onmessage: ((event: MessageEvent) => void) | null = null;
      postMessage(data: { audio?: Float32Array }) {
        postedAudio = data.audio ?? null;
        this.onmessage?.({ data: { type: "result", segments: [], beats: [], bpm: null, key: null, meter: null } } as MessageEvent);
      }
      terminate() {}
    }
    vi.stubGlobal("Worker", CaptureWorker);
    vi.stubGlobal(
      "AudioContext",
      class {
        sampleRate = 16000;
        close = close;
        async decodeAudioData() {
          return {
            sampleRate: 16000,
            duration: 1,
            numberOfChannels: 2,
            length: 4,
            getChannelData: (channel: number) => (channel === 0 ? left : right),
          };
        }
      },
    );
    render(<LocalPage />);
    const input = screen.getByLabelText("Choose an audio file");
    const file = new File([new Uint8Array(16)], "song.wav", { type: "audio/wav" });
    Object.defineProperty(file, "arrayBuffer", { value: async () => new ArrayBuffer(16) });
    fireEvent.change(input, { target: { files: [file] } });
    await vi.waitFor(() => expect(postedAudio).not.toBeNull());
    expect(Array.from(postedAudio as unknown as Float32Array)).toEqual([0.5, 0.5, 0.5, 0.5]);
    expect(close).toHaveBeenCalled();
  });

  it("ignores stale results from a previous analysis", async () => {
    const workers: ControlledWorker[] = [];
    vi.stubGlobal(
      "Worker",
      class extends ControlledWorker {
        constructor() {
          super(workers);
        }
      },
    );
    render(<LocalPage />);
    const input = screen.getByLabelText("Choose an audio file");
    const makeFile = (name: string) => {
      const file = new File([new Uint8Array(16)], name, { type: "audio/wav" });
      Object.defineProperty(file, "arrayBuffer", { value: async () => new ArrayBuffer(16) });
      return file;
    };
    act(() => {
      fireEvent.change(input, { target: { files: [makeFile("a.wav")] } });
      fireEvent.change(input, { target: { files: [makeFile("b.wav")] } });
    });
    await vi.waitFor(() => expect(workers.length).toBe(2));
    expect(workers[0].terminated).toBe(true);
    // stale message from the first (terminated) worker is ignored
    workers[0].emit({ type: "result", segments: [{ start: 0, end: 2, chord: "F", confidence: 0 }], beats: [], bpm: null, key: null, meter: null });
    expect(screen.queryByRole("button", { name: /^Change chord F at 0:00/ })).not.toBeInTheDocument();
    // current worker applies
    workers[1].emit({ type: "result", segments: [{ start: 0, end: 2, chord: "C", confidence: 0 }], beats: [], bpm: null, key: null, meter: null });
    expect(await screen.findByRole("button", { name: /^Change chord C at 0:00/ })).toBeInTheDocument();
  });

  it("disables file input and mic button while processing", async () => {
    const workers: ControlledWorker[] = [];
    vi.stubGlobal(
      "Worker",
      class extends ControlledWorker {
        constructor() {
          super(workers);
        }
      },
    );
    render(<LocalPage />);
    const input = screen.getByLabelText("Choose an audio file");
    const file = new File([new Uint8Array(16)], "song.wav", { type: "audio/wav" });
    Object.defineProperty(file, "arrayBuffer", { value: async () => new ArrayBuffer(16) });
    fireEvent.change(input, { target: { files: [file] } });
    await vi.waitFor(() => expect(workers.length).toBe(1));
    expect(screen.getByLabelText("Choose an audio file")).toBeDisabled();
    expect(screen.getByRole("button", { name: /record from microphone/i })).toBeDisabled();
  });
});

class ControlledWorker {
  onmessage: ((event: MessageEvent) => void) | null = null;
  terminated = false;
  constructor(list: ControlledWorker[]) {
    list.push(this);
  }
  postMessage() {}
  terminate() {
    this.terminated = true;
  }
  emit(data: unknown) {
    this.onmessage?.({ data } as MessageEvent);
  }
}
