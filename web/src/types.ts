export type Status = "queued" | "processing" | "ready" | "failed";

export interface ChordSegment {
  start: number;
  end: number;
  chord: string;
  confidence: number;
}

export interface AnalysisResult {
  segments: ChordSegment[];
  instrument: string;
  model: string;
  bpm?: number | null;
}

export interface SongMeta {
  id: string;
  title: string;
  source: string;
  status: Status;
  error: string | null;
  duration: number | null;
}

export interface SearchResult {
  id: string;
  title: string;
  channel: string;
  duration: number;
  thumbnail: string;
  url: string;
}

export interface SongResponse {
  meta: SongMeta;
  analysis: AnalysisResult | null;
  status: Status;
}
