import { nativeRecorderAvailable, recordingToBlob, startNativeRecording, stopNativeRecording } from "./nativeRecorder";

/** A microphone recording source. */
export interface AudioCapture {
  start(): Promise<void>;
  stop(): Promise<Blob>;
}

type CaptureMode = "idle" | "webview" | "native";

/** Preferred recording MIME type, if the WebView `MediaRecorder` supports one. */
function recordingMimeType(): string | undefined {
  for (const type of ["audio/webm", "audio/mp4", "audio/ogg"]) {
    if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(type)) return type;
  }
  return undefined;
}

const DENIAL_NAMES = new Set(["NotAllowedError", "PermissionDeniedError", "SecurityError", "PERMISSION_DENIED"]);
const DENIAL_MESSAGE = /permission denied|PERMISSION_DENIED|not allowed/i;

function isPermissionDenied(cause: unknown): boolean {
  if (cause == null) return false;
  if (typeof cause === "string") return DENIAL_MESSAGE.test(cause);
  const { name, code, message } = cause as { name?: unknown; code?: unknown; message?: unknown };
  if (typeof name === "string" && DENIAL_NAMES.has(name)) return true;
  if (code === "PERMISSION_DENIED" || code === "NotAllowedError" || code === "SecurityError") return true;
  return typeof message === "string" && DENIAL_MESSAGE.test(message);
}

function messageOf(cause: unknown): string | undefined {
  if (typeof cause === "string") return cause;
  if (cause && typeof (cause as { message?: unknown }).message === "string") return (cause as { message: string }).message;
  return undefined;
}

function notAllowedError(...causes: unknown[]): Error {
  // Prefer a cause that is itself a permission denial over ancillary errors (e.g. native unavailable).
  const message =
    causes.filter(isPermissionDenied).map(messageOf).find(Boolean) ??
    causes.map(messageOf).find(Boolean) ??
    "Microphone permission denied";
  const error = new Error(message);
  error.name = "NotAllowedError";
  return error;
}

/**
 * Create a mic capture. WebView-first: `getUserMedia` + `MediaRecorder`, falling
 * back to the native recorder on any WebView failure. Permission denial
 * surfaces as an `Error` with name `NotAllowedError`.
 */
export function createAudioCapture(): AudioCapture {
  let mode: CaptureMode = "idle";
  let recorder: MediaRecorder | null = null;
  let stream: MediaStream | null = null;
  let chunks: Blob[] = [];
  let mimeType: string | undefined;

  function stopStreamTracks(activeStream: MediaStream | null) {
    activeStream?.getTracks().forEach((track) => track.stop());
  }

  async function start(): Promise<void> {
    let webviewCause: unknown;
    try {
      const mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      try {
        const nextMimeType = recordingMimeType();
        const nextRecorder = new MediaRecorder(mediaStream, nextMimeType ? { mimeType: nextMimeType } : undefined);
        const nextChunks: Blob[] = [];
        nextRecorder.ondataavailable = (event) => nextChunks.push(event.data);
        nextRecorder.start();
        stream = mediaStream;
        recorder = nextRecorder;
        chunks = nextChunks;
        mimeType = nextMimeType;
        mode = "webview";
        return;
      } catch (cause) {
        stopStreamTracks(mediaStream);
        throw cause;
      }
    } catch (cause) {
      webviewCause = cause;
    }

    // Any WebView failure falls back to the native recorder.
    try {
      await startNativeRecording();
      mode = "native";
    } catch (nativeCause) {
      if (isPermissionDenied(nativeCause) || isPermissionDenied(webviewCause)) {
        throw notAllowedError(nativeCause, webviewCause);
      }
      // Native exists but failed for another reason; otherwise surface the original WebView failure.
      throw nativeRecorderAvailable() ? nativeCause : webviewCause;
    }
  }

  async function stop(): Promise<Blob> {
    const activeMode = mode;
    mode = "idle";
    if (activeMode === "native") {
      try {
        return recordingToBlob(await stopNativeRecording());
      } catch (cause) {
        if (isPermissionDenied(cause)) throw notAllowedError(cause);
        throw cause;
      }
    }
    if (activeMode !== "webview" || !recorder) throw new Error("No active recording.");
    const activeRecorder = recorder;
    const activeStream = stream;
    const activeChunks = chunks;
    const activeMimeType = mimeType;
    recorder = null;
    stream = null;
    chunks = [];
    mimeType = undefined;
    return new Promise<Blob>((resolve, reject) => {
      const done = () => stopStreamTracks(activeStream);
      activeRecorder.onstop = () => {
        done();
        resolve(new Blob(activeChunks, { type: activeMimeType ?? "audio/webm" }));
      };
      activeRecorder.onerror = () => {
        done();
        reject(new Error("Could not stop the microphone recording."));
      };
      try {
        activeRecorder.stop();
      } catch (cause) {
        done();
        reject(cause);
      }
    });
  }

  return { start, stop };
}
