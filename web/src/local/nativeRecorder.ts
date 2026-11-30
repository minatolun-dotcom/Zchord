import { Capacitor, registerPlugin } from "@capacitor/core";

/** A recording captured by the native `AudioRecorder` plugin. */
export interface NativeRecording {
  /** Base64-encoded audio bytes. */
  data: string;
  /** MIME type of the recorded audio, e.g. "audio/mp4". */
  mimeType: string;
}

/** Native plugin contract implemented by `AudioRecorderPlugin` on Android. */
export interface NativeRecorderPlugin {
  start(): Promise<void>;
  stop(): Promise<NativeRecording>;
}

const PLUGIN_NAME = "AudioRecorder";

let injectedPlugin: NativeRecorderPlugin | null = null;
let registeredPlugin: NativeRecorderPlugin | null = null;

/**
 * Override the plugin used internally; pass `null` to restore the
 * Capacitor-registered plugin. Mainly for tests.
 */
export function setNativeRecorderPlugin(plugin: NativeRecorderPlugin | null): void {
  injectedPlugin = plugin;
}

/** Whether a native audio recorder is available on this platform. */
export function nativeRecorderAvailable(): boolean {
  if (injectedPlugin) return true;
  try {
    return Capacitor.isNativePlatform() && Capacitor.isPluginAvailable(PLUGIN_NAME);
  } catch {
    return false;
  }
}

/** Start capturing audio with the native recorder. */
export async function startNativeRecording(): Promise<void> {
  await requireNativeRecorderPlugin().start();
}

/** Stop capturing and return the recorded audio. */
export async function stopNativeRecording(): Promise<NativeRecording> {
  return requireNativeRecorderPlugin().stop();
}

/** Decode a base64 native recording into a `Blob`. */
export function recordingToBlob(recording: NativeRecording): Blob {
  const binary = atob(recording.data);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return new Blob([bytes], { type: recording.mimeType });
}

function requireNativeRecorderPlugin(): NativeRecorderPlugin {
  if (injectedPlugin) return injectedPlugin;
  if (nativeRecorderAvailable()) return registeredNativeRecorder();
  throw new Error("Native recorder is not available");
}

function registeredNativeRecorder(): NativeRecorderPlugin {
  if (!registeredPlugin) {
    registeredPlugin = registerPlugin<NativeRecorderPlugin>(PLUGIN_NAME);
  }
  return registeredPlugin;
}
