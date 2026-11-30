import { analyse, createOnnxSession, type ModelSession } from "./analysis";
import { loadMel, loadWindow } from "./features";

let session: ModelSession | null = null;

self.onmessage = async (event: MessageEvent) => {
  const message = event.data as { type: string; audio?: Float32Array; sampleRate?: number };
  if (message.type !== "analyse" || !message.audio) return;
  try {
    const post = (data: unknown) => (self as unknown as Worker).postMessage(data);
    post({ type: "progress", step: "features", value: 0.1 });
    const [mel, window] = await Promise.all([loadMel(), loadWindow()]);
    session ??= await createOnnxSession();
    post({ type: "progress", step: "model", value: 0.45 });
    const { features, symbols } = await analyse(
      message.audio,
      message.sampleRate ?? 16000,
      mel,
      window,
      session,
    );
    post({ type: "result", features, symbols });
  } catch (error) {
    (self as unknown as Worker).postMessage({
      type: "error",
      message: error instanceof Error ? error.message : String(error),
    });
  }
};

export {};
