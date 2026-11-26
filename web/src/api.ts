import type {
  AdminCompare,
  AdminDataset,
  AdminErrors,
  AdminMetrics,
  AnalysisResult,
  ChordSegment,
  SearchResult,
  SongMeta,
  SongResponse,
} from "./types";

function detailText(value: unknown): string {
  if (typeof value === "string") return value;
  if (value && typeof value === "object") return JSON.stringify(value);
  return value == null ? "" : String(value);
}

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = "";
    try {
      const body: unknown = await response.json();
      if (body && typeof body === "object" && "detail" in body) {
        detail = detailText((body as { detail: unknown }).detail);
      }
    } catch {
      // A non-JSON error still deserves a readable message.
    }
    const error = new Error(
      detail || `Request failed (${response.status}).`,
    ) as Error & { status?: number };
    error.status = response.status;
    throw error;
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

  saveSegments(id: string, segments: ChordSegment[]): Promise<AnalysisResult> {
    return fetch(`/api/songs/${encodeURIComponent(id)}/segments`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ segments }),
    }).then(readJson<AnalysisResult>);
  },

  getAdminDatasets(): Promise<AdminDataset[]> {
    return fetch("/api/admin/datasets").then(readJson<AdminDataset[]>);
  },

  getAdminMetrics(): Promise<AdminMetrics> {
    return fetch("/api/admin/metrics").then(readJson<AdminMetrics>);
  },

  getAdminErrors(): Promise<AdminErrors> {
    return fetch("/api/admin/errors").then(readJson<AdminErrors>);
  },

  getAdminCompare(trackId: string): Promise<AdminCompare> {
    return fetch(`/api/admin/compare/${encodeURIComponent(trackId)}`).then(
      readJson<AdminCompare>,
    );
  },
};
