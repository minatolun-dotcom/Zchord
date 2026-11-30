import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

const runMock = vi.fn();

vi.mock("./analysis", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./analysis")>();
  return {
    ...actual,
    createOnnxSession: vi.fn(async () => ({ run: runMock })),
  };
});
vi.mock("./features", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./features")>();
  return {
    ...actual,
    loadMel: vi.fn(async () => new Float32Array(128 * 1025)),
    loadWindow: vi.fn(async () => new Float32Array(2048)),
  };
});

type OnMessage = (event: MessageEvent) => void;
const workerSelf: { onmessage: OnMessage | null; postMessage: (data: unknown) => void } = {
  onmessage: null,
  postMessage: vi.fn(),
};

beforeAll(async () => {
  vi.stubGlobal("self", workerSelf);
  await import("./analysis.worker");
});

beforeEach(() => {
  vi.clearAllMocks();
});

afterAll(() => {
  vi.unstubAllGlobals();
});

function dispatch(audio: Float32Array) {
  workerSelf.onmessage?.({
    data: { type: "analyse", audio, sampleRate: 16000 },
  } as MessageEvent);
}

function result(): Record<string, unknown> | undefined {
  const calls = vi.mocked(workerSelf.postMessage).mock.calls;
  return calls.map(([data]) => data as Record<string, unknown>).find((data) => data.type === "result");
}

describe("analysis worker", () => {
  it("returns an empty result for silent audio without running the model", async () => {
    dispatch(new Float32Array(16000));
    await vi.waitFor(() => expect(result()).toBeDefined());
    expect(result()).toMatchObject({ symbols: [], segments: [], beats: [], bpm: null, key: null });
    expect(runMock).not.toHaveBeenCalled();
  });

  it("returns an empty result for very short audio without throwing", async () => {
    dispatch(new Float32Array(100));
    await vi.waitFor(() => expect(result()).toBeDefined());
    expect(result()).toMatchObject({ symbols: [], segments: [] });
    expect(runMock).not.toHaveBeenCalled();
  });

  it("runs the model for a signal-bearing buffer", async () => {
    const audio = new Float32Array(16000);
    for (let i = 0; i < audio.length; i++) audio[i] = 0.3 * Math.sin((2 * Math.PI * 261.63 * i) / 16000);
    runMock.mockResolvedValue({ logits: { data: new Float32Array(22 * 109) } });
    dispatch(audio);
    await vi.waitFor(() => expect(result()).toBeDefined());
    expect(runMock).toHaveBeenCalled();
  });
});
