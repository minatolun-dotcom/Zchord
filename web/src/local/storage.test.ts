import { beforeEach, describe, expect, it, vi } from "vitest";
import { loadLocalSong, saveLocalCorrection, saveLocalSong } from "./storage";

describe("local storage", () => {
  beforeEach(() => {
  const store = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    clear: () => store.clear(),
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => void store.set(k, v),
  });
});

  it("saves and reloads a local song", async () => {
    await saveLocalSong({ id: "one", title: "Local", segments: [], createdAt: 1 });
    const loaded = await loadLocalSong("one");
    expect(loaded?.title).toBe("Local");
  });

  it("updates only the segments on a correction", async () => {
    await saveLocalSong({
      id: "one",
      title: "Local",
      segments: [{ start: 0, end: 1, chord: "C", confidence: 0.5 }],
      createdAt: 1,
    });
    await saveLocalCorrection("one", [{ start: 0, end: 1, chord: "G", confidence: 1 }]);
    const loaded = await loadLocalSong("one");
    expect(loaded?.segments[0].chord).toBe("G");
    expect(loaded?.title).toBe("Local");
  });
});
