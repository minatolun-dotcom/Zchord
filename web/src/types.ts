export type Status = "queued" | "processing" | "ready" | "failed";
export type DisplayMode = "beginner" | "intermediate" | "advanced";

export interface KeyRegion {
  start: number;
  end: number;
  key: string;
  confidence: number;
}

export interface ChordSegment {
  start: number;
  end: number;
  chord: string;
  confidence: number;
  /** Genuine bass note in advanced mode; absent in older stored analyses. */
  bass?: string | null;
}

export interface AnalysisResult {
  segments: ChordSegment[];
  instrument: string;
  model: string;
  bpm?: number | null;
  engine?: string;
  engine_version?: string;
  /** Detected key of the recording, independent of the Transpose control. */
  key?: string | null;
  key_regions?: KeyRegion[] | null;
  /** Bounded scores aligned with segments; never probabilities or percentages. */
  match_strength?: number[] | null;
}

export interface DisplaySegment extends ChordSegment {
  simplified: boolean;
  inversion: string | null;
  borrowed: boolean;
  keyChange: boolean;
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
