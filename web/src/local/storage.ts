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

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = globalThis.indexedDB.open(STORE, 1);
    request.onupgradeneeded = () => request.result.createObjectStore("songs");
    request.onerror = () => reject(request.error);
    request.onsuccess = () => resolve(request.result);
  });
}

/** Prefer IndexedDB; fall back to localStorage when the browser blocks it. */
export async function saveLocalSong(song: LocalSong): Promise<void> {
  globalThis.localStorage.setItem(key(song.id), JSON.stringify(song));
  if (!globalThis.indexedDB) return;
  try {
    const database = await openDatabase();
    await new Promise<void>((resolve, reject) => {
      const transaction = database.transaction("songs", "readwrite");
      transaction.objectStore("songs").put(song, song.id);
      transaction.oncomplete = () => resolve();
      transaction.onerror = () => reject(transaction.error);
    });
  } catch {
    // localStorage already holds the song; an IDB failure is not fatal.
  }
}

export async function saveLocalCorrection(id: string, segments: ChordSegment[]): Promise<void> {
  const existing = await loadLocalSong(id);
  if (!existing) return;
  await saveLocalSong({ ...existing, segments });
}

export async function loadLocalSong(id: string): Promise<LocalSong | null> {
  if (globalThis.indexedDB) {
    try {
      const database = await openDatabase();
      const fromDatabase = await new Promise<LocalSong | null>((resolve, reject) => {
        const request = database.transaction("songs", "readonly").objectStore("songs").get(id);
        request.onsuccess = () => resolve((request.result as LocalSong | undefined) ?? null);
        request.onerror = () => reject(request.error);
      });
      if (fromDatabase) return fromDatabase;
    } catch {
      // IDB can be blocked or fallible; localStorage still holds the song.
    }
  }
  const raw = globalThis.localStorage.getItem(key(id));
  if (!raw) return null;
  try {
    return JSON.parse(raw) as LocalSong;
  } catch {
    return null;
  }
}

/** A user correction is a segment the user explicitly fixed (confidence 1). */
export function isCorrected(segment: ChordSegment): boolean {
  return segment.confidence === 1;
}

function nearestByStart(candidates: ChordSegment[], start: number): ChordSegment | null {
  let best: ChordSegment | null = null;
  let bestDistance = Infinity;
  for (const candidate of candidates) {
    const distance = Math.abs(candidate.start - start);
    if (distance < bestDistance) {
      best = candidate;
      bestDistance = distance;
    }
  }
  return best;
}

/**
 * Overlay saved corrections onto freshly analysed segments, matching each
 * segment to the saved correction with the nearest start time. A corrected
 * chord is never overwritten with a raw model chord.
 */
export function mergeSavedCorrections(segments: ChordSegment[], corrections: ChordSegment[]): ChordSegment[] {
  if (!corrections.length) return segments;
  return segments.map((segment) => {
    const saved = nearestByStart(corrections, segment.start);
    if (!saved) return segment;
    return { ...segment, chord: saved.chord, confidence: saved.confidence };
  });
}
