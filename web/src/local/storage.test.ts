import { beforeEach, describe, expect, it, vi } from "vitest";
import { loadLocalSong, saveLocalCorrection, saveLocalSong } from "./storage";

/** Minimal IndexedDB stand-in so the persistence path is actually exercised. */
function fakeIndexedDb() {
  const rows = new Map<string, unknown>();
  const makeStore = () => ({
    put(value: unknown, id: string) {
      rows.set(id, value);
    },
    get(id: string) {
      const request: { result?: unknown; onsuccess?: () => void; onerror?: () => void } = {};
      queueMicrotask(() => {
        request.result = rows.get(id);
        request.onsuccess?.();
      });
      return request;
    },
  });
  const database = {
    createObjectStore: () => makeStore(),
    transaction: () => {
      const transaction: { objectStore: () => unknown; oncomplete?: () => void; onerror?: () => void } = {
        objectStore: () => makeStore(),
      };
      queueMicrotask(() => transaction.oncomplete?.());
      return transaction;
    },
  };
  return {
    rows,
    open() {
      const request: {
        result: typeof database;
        onupgradeneeded?: () => void;
        onsuccess?: () => void;
        onerror?: () => void;
      } = { result: database };
      queueMicrotask(() => {
        request.onupgradeneeded?.();
        request.onsuccess?.();
      });
      return request;
    },
  };
}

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

  it("reads back a song through IndexedDB when available", async () => {
    const database = fakeIndexedDb();
    vi.stubGlobal("indexedDB", database);
    await saveLocalSong({ id: "idb", title: "From IDB", segments: [], createdAt: 2 });
    expect(database.rows.has("idb")).toBe(true);
    expect((await loadLocalSong("idb"))?.title).toBe("From IDB");
  });

  it("falls back to localStorage when IndexedDB fails", async () => {
    vi.stubGlobal("indexedDB", {
      open() {
        const request: { onerror?: () => void } = {};
        queueMicrotask(() => request.onerror?.());
        return request;
      },
    });
    await saveLocalSong({ id: "fallback", title: "Fallback", segments: [], createdAt: 3 });
    expect((await loadLocalSong("fallback"))?.title).toBe("Fallback");
  });
});

describe("mergeSavedCorrections", () => {
  it("overlays saved corrections onto new segments by nearest start time", async () => {
    const { mergeSavedCorrections } = await import("./storage");
    const merged = mergeSavedCorrections(
      [
        { start: 0, end: 2, chord: "C", confidence: 0 },
        { start: 2, end: 4, chord: "F", confidence: 0 },
      ],
      [
        { start: 0.1, end: 2, chord: "G", confidence: 1 },
        { start: 2.1, end: 4, chord: "A", confidence: 1 },
      ],
    );
    expect(merged[0].chord).toBe("G");
    expect(merged[0].confidence).toBe(1);
    expect(merged[1].chord).toBe("A");
  });

  it("never overwrites a corrected chord with a raw model chord", async () => {
    const { mergeSavedCorrections } = await import("./storage");
    const merged = mergeSavedCorrections(
      [{ start: 0, end: 2, chord: "C", confidence: 0 }],
      [{ start: 0, end: 2, chord: "G", confidence: 1 }],
    );
    expect(merged[0].chord).toBe("G");
  });

  it("returns segments unchanged when there are no saved corrections", async () => {
    const { mergeSavedCorrections } = await import("./storage");
    const segments = [{ start: 0, end: 2, chord: "C", confidence: 0 }];
    expect(mergeSavedCorrections(segments, [])).toBe(segments);
  });
});
