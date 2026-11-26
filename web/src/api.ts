import type { SearchResult, SongMeta, SongResponse } from "./types";

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = "";
    try {
      const body: unknown = await response.json();
      if (body && typeof body === "object" && "detail" in body) {
        detail = String((body as { detail: unknown }).detail);
      }
    } catch {
      // A non-JSON error still deserves a readable message.
    }
    throw new Error(detail || `Request failed (${response.status}).`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  uploadFile(file: File): Promise<SongMeta> {
    const body = new FormData();
    body.append("file", file);
    return fetch("/api/songs/upload", { method: "POST", body }).then(readJson<SongMeta>);
  },

  analyzeYoutube(url: string): Promise<SongMeta> {
    return fetch("/api/songs/youtube", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    }).then(readJson<SongMeta>);
  },

  searchYoutube(q: string): Promise<SearchResult[]> {
    return fetch(`/api/youtube/search?q=${encodeURIComponent(q)}`).then(
      readJson<SearchResult[]>,
    );
  },

  getSong(id: string): Promise<SongResponse> {
    return fetch(`/api/songs/${encodeURIComponent(id)}`).then(readJson<SongResponse>);
  },
};
