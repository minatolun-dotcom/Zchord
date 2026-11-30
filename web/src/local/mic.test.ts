import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setNativeRecorderPlugin, type NativeRecorderPlugin } from "./nativeRecorder";
import { createAudioCapture } from "./mic";

const SAMPLE_BASE64 = btoa("fake native audio bytes");

function fakeNativePlugin(overrides: Partial<NativeRecorderPlugin> = {}): NativeRecorderPlugin {
  return {
    start: vi.fn().mockResolvedValue(undefined),
    stop: vi.fn().mockResolvedValue({ data: SAMPLE_BASE64, mimeType: "audio/mp4" }),
    ...overrides,
  };
}

function stubGetUserMedia(getUserMedia: (constraints: MediaStreamConstraints) => Promise<MediaStream>) {
  vi.stubGlobal("navigator", { mediaDevices: { getUserMedia } });
}

function readBlobText(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(blob);
  });
}

class FakeMediaRecorder {
  static isTypeSupported = vi.fn((_type: string) => false);
  ondataavailable: ((event: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  readonly stream: MediaStream;
  readonly options?: MediaRecorderOptions;
  started = false;

  constructor(stream: MediaStream, options?: MediaRecorderOptions) {
    this.stream = stream;
    this.options = options;
  }

  start() {
    this.started = true;
  }

  stop() {
    this.ondataavailable?.({ data: new Blob(["webview audio bytes"], { type: this.options?.mimeType ?? "audio/webm" }) });
    this.onstop?.();
  }
}

afterEach(() => {
  setNativeRecorderPlugin(null);
  vi.unstubAllGlobals();
});

describe("createAudioCapture", () => {
  beforeEach(() => {
    FakeMediaRecorder.isTypeSupported.mockReturnValue(false);
  });

  it("records through WebView MediaRecorder when getUserMedia succeeds", async () => {
    const trackStop = vi.fn();
    const getUserMedia = vi.fn().mockResolvedValue({ getTracks: () => [{ stop: trackStop }] });
    stubGetUserMedia(getUserMedia);
    vi.stubGlobal("MediaRecorder", FakeMediaRecorder);
    const native = fakeNativePlugin();
    setNativeRecorderPlugin(native);

    const capture = createAudioCapture();
    await capture.start();
    const blob = await capture.stop();

    expect(getUserMedia).toHaveBeenCalledWith({ audio: true });
    expect(blob.size).toBeGreaterThan(0);
    expect(await readBlobText(blob)).toBe("webview audio bytes");
    expect(trackStop).toHaveBeenCalled();
    // WebView path started; the native recorder must not be used.
    expect(native.start).not.toHaveBeenCalled();
    expect(native.stop).not.toHaveBeenCalled();
  });

  it("uses the first supported recording MIME type", async () => {
    FakeMediaRecorder.isTypeSupported.mockImplementation((type: string) => type === "audio/mp4");
    stubGetUserMedia(vi.fn().mockResolvedValue({ getTracks: () => [] }));
    vi.stubGlobal("MediaRecorder", FakeMediaRecorder);

    const capture = createAudioCapture();
    await capture.start();
    const blob = await capture.stop();

    expect(blob.type).toBe("audio/mp4");
  });

  it("falls back to the native recorder when WebView getUserMedia fails", async () => {
    vi.stubGlobal("navigator", { mediaDevices: { getUserMedia: vi.fn().mockRejectedValue(new Error("unavailable")) } });
    const native = fakeNativePlugin();
    setNativeRecorderPlugin(native);
    const capture = createAudioCapture();
    await capture.start();
    const blob = await capture.stop();
    expect(blob.size).toBeGreaterThan(0);
    expect(native.start).toHaveBeenCalled();
    expect(native.stop).toHaveBeenCalled();
  });

  it("falls back to the native recorder when WebView MediaRecorder cannot start", async () => {
    stubGetUserMedia(vi.fn().mockResolvedValue({ getTracks: () => [] }));
    vi.stubGlobal(
      "MediaRecorder",
      class {
        constructor() {
          throw new Error("MediaRecorder not supported");
        }
      },
    );
    const native = fakeNativePlugin();
    setNativeRecorderPlugin(native);

    const capture = createAudioCapture();
    await capture.start();

    expect(native.start).toHaveBeenCalled();
  });

  it("returns native recordings as a Blob when the native path started", async () => {
    vi.stubGlobal("navigator", { mediaDevices: { getUserMedia: vi.fn().mockRejectedValue(new Error("unavailable")) } });
    const native = fakeNativePlugin();
    setNativeRecorderPlugin(native);

    const capture = createAudioCapture();
    await capture.start();
    const blob = await capture.stop();

    expect(blob.type).toBe("audio/mp4");
    expect(await readBlobText(blob)).toBe("fake native audio bytes");
  });

  it("surfaces native permission denial as NotAllowedError", async () => {
    vi.stubGlobal("navigator", { mediaDevices: { getUserMedia: vi.fn().mockRejectedValue(new Error("unavailable")) } });
    const denial = Object.assign(new Error("Microphone permission denied"), { code: "PERMISSION_DENIED" });
    setNativeRecorderPlugin(fakeNativePlugin({ start: vi.fn().mockRejectedValue(denial) }));

    const capture = createAudioCapture();
    const promise = capture.start();

    await expect(promise).rejects.toMatchObject({ name: "NotAllowedError" });
    await expect(promise).rejects.toBeInstanceOf(Error);
  });

  it("surfaces native permission denial from stop as NotAllowedError", async () => {
    vi.stubGlobal("navigator", { mediaDevices: { getUserMedia: vi.fn().mockRejectedValue(new Error("unavailable")) } });
    const denial = Object.assign(new Error("Microphone permission denied"), { code: "PERMISSION_DENIED" });
    setNativeRecorderPlugin(fakeNativePlugin({ stop: vi.fn().mockRejectedValue(denial) }));

    const capture = createAudioCapture();
    await capture.start();

    await expect(capture.stop()).rejects.toMatchObject({ name: "NotAllowedError" });
  });

  it("preserves WebView permission denial when no native recorder is available", async () => {
    stubGetUserMedia(vi.fn().mockRejectedValue(new DOMException("denied", "NotAllowedError")));

    const capture = createAudioCapture();

    await expect(capture.start()).rejects.toMatchObject({ name: "NotAllowedError" });
  });

  it("prefers the denial cause over native-unavailable when WebView denial precedes no native fallback", async () => {
    // WebView denial + native recorder unavailable: message must reflect the denial, not "Native recorder is not available".
    stubGetUserMedia(vi.fn().mockRejectedValue(new DOMException("User denied microphone", "NotAllowedError")));

    const capture = createAudioCapture();
    const promise = capture.start();

    await expect(promise).rejects.toMatchObject({ name: "NotAllowedError", message: "User denied microphone" });
    await expect(promise).rejects.not.toMatchObject({ message: expect.stringMatching(/native recorder is not available/i) });
  });
});
