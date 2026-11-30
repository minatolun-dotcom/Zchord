import type { ChordSegment } from "../types";

export interface LocalSong {
  id: string;
  title: string;
  segments: ChordSegment[];
  createdAt: number;
}

const STORE = "zchord-local";

function key(id: string): string {
  return `${STORE}:${id}`;
}

/** Prefer IndexedDB; fall back to localStorage when the browser blocks it. */
export async function saveLocalSong(song: LocalSong): Promise<void> {
  globalThis.localStorage.setItem(key(song.id), JSON.stringify(song));
  const database = globalThis.indexedDB;
  if (!database) return;
  await new Promise<void>((resolve, reject) => {
    const request = database.open(STORE, 1);
    request.onupgradeneeded = () => request.result.createObjectStore("songs");
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      const transaction = request.result.transaction("songs", "readwrite");
      transaction.objectStore("songs").put(song, song.id);
      transaction.oncomplete = () => resolve();
      transaction.onerror = () => reject(transaction.error);
    };
  });
}

export async function saveLocalCorrection(id: string, segments: ChordSegment[]): Promise<void> {
  const existing = await loadLocalSong(id);
  if (!existing) return;
  await saveLocalSong({ ...existing, segments });
}

export async function loadLocalSong(id: string): Promise<LocalSong | null> {
  const raw = globalThis.localStorage.getItem(key(id));
  if (!raw) return null;
  try {
    return JSON.parse(raw) as LocalSong;
  } catch {
    return null;
  }
}
