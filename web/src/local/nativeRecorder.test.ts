import { afterEach, describe, expect, it, vi } from "vitest";
import {
  nativeRecorderAvailable,
  recordingToBlob,
  setNativeRecorderPlugin,
  startNativeRecording,
  stopNativeRecording,
  type NativeRecorderPlugin,
} from "./nativeRecorder";

const SAMPLE_BASE64 = btoa("fake native audio bytes");

function readBlobText(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(blob);
  });
}

function fakePlugin(overrides: Partial<NativeRecorderPlugin> = {}): NativeRecorderPlugin {
  return {
    start: vi.fn().mockResolvedValue(undefined),
    stop: vi.fn().mockResolvedValue({ data: SAMPLE_BASE64, mimeType: "audio/webm" }),
    ...overrides,
  };
}

afterEach(() => {
  setNativeRecorderPlugin(null);
});

describe("native recorder", () => {
  it("converts a base64 native recording into a Blob", async () => {
    setNativeRecorderPlugin(fakePlugin());
    const recording = await stopNativeRecording();
    expect(recording.mimeType).toBe("audio/webm");
    const blob = recordingToBlob(recording);
    expect(blob.type).toBe("audio/webm");
    expect(blob.size).toBeGreaterThan(0);
  });

  it("decodes base64 data back to the original bytes", async () => {
    setNativeRecorderPlugin(fakePlugin());
    const blob = recordingToBlob(await stopNativeRecording());
    expect(await readBlobText(blob)).toBe("fake native audio bytes");
  });

  it("reports availability when a plugin is injected", () => {
    expect(nativeRecorderAvailable()).toBe(false);
    setNativeRecorderPlugin(fakePlugin());
    expect(nativeRecorderAvailable()).toBe(true);
  });

  it("starts recording through the injected plugin", async () => {
    const plugin = fakePlugin();
    setNativeRecorderPlugin(plugin);
    await startNativeRecording();
    expect(plugin.start).toHaveBeenCalledOnce();
  });

  it("returns the plugin's recording from stopNativeRecording", async () => {
    const plugin = fakePlugin();
    setNativeRecorderPlugin(plugin);
    await expect(stopNativeRecording()).resolves.toEqual({ data: SAMPLE_BASE64, mimeType: "audio/webm" });
    expect(plugin.stop).toHaveBeenCalledOnce();
  });

  it("rejects when no native plugin is available", async () => {
    await expect(startNativeRecording()).rejects.toThrow();
    await expect(stopNativeRecording()).rejects.toThrow();
  });
});
