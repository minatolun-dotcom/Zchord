export type Status = "queued" | "processing" | "ready" | "failed";
export type DisplayMode = "beginner" | "intermediate" | "advanced";

export interface KeyRegion {
  start: number;
  end: number;
  key: string;
  confidence: number;
}

/** Bounded time-signature evidence; bar_times are absolute start times in seconds. */
export interface MeterInfo {
  signature: string;
  confidence: number;
  bar_times: number[];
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
  /** Bounded meter evidence; null when no bar structure could be inferred. */
  meter?: MeterInfo | null;
  /** Bounded scores aligned with segments; never probabilities or percentages. */
  match_strength?: number[] | null;
}

export interface DisplaySegment extends ChordSegment {
  simplified: boolean;
  /** Low-confidence frame evidence; never creates an isolated transition. */
  uncertain: boolean;
  /** True only at a real, normalized chord change aligned to a beat. */
  startsPhrase: boolean;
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
  /** Coarse real progress (0..1) and the active backend stage, when available. */
  progress?: number | null;
  progress_stage?: string | null;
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

/** Read-only admin views. Blocked values stay null with a reason, never zero. */

export type DatasetStatus = "ok" | "blocked" | "annotation_only";

export interface AdminDataset {
  name: string;
  license: string;
  commercial_ok: boolean;
  audio_available: boolean;
  status: DatasetStatus;
  reason: string | null;
  citation: string;
  source_url: string;
}

export interface AdminMetricValue {
  median: number | null;
  min: number | null;
  per_annotator: number[];
  blocked: boolean;
  reason: string | null;
}

export interface AdminMetricSection {
  status: "ok" | "blocked";
  tracks: number;
  values: Record<string, AdminMetricValue>;
}

export interface AdminMetrics {
  status: "ok" | "blocked";
  reason: string | null;
  source: string;
  engines: string[];
  modes: string[];
  metrics: Record<string, Record<string, AdminMetricSection>>;
}

export interface AdminErrors {
  status: "ok" | "blocked";
  reason: string | null;
  source: string;
  buckets: string[];
  counts: Record<string, Record<string, Record<string, number | null>>>;
}

export interface AdminCompareFrame {
  start: number;
  end: number;
  predicted: string | null;
  annotated: string | null;
}

export interface AdminCompareTimeline {
  annotator_id: string;
  frames: AdminCompareFrame[];
}

export interface AdminCompareMetrics {
  root_accuracy: number | null;
  per_annotator: Array<Record<string, number>>;
  blocked: string[];
  annotator_ids: string[];
  spread: Record<string, Record<string, number>>;
  blocked_reasons: Record<string, string>;
}

export interface AdminAnnotation {
  track_id: string;
  source_path: string;
  annotator_id: string;
  source_format: string;
  original_label: string;
  normalized: string;
  segments: ChordSegment[];
  metadata: Record<string, string>;
  license: string;
}

export interface AdminCompareEngine {
  status: "ok" | "blocked";
  reason: string | null;
  engine: string;
  engine_version: string;
  segments: ChordSegment[];
  key?: string | null;
  timeline: AdminCompareTimeline[];
  metrics: AdminCompareMetrics | null;
  errors: Record<string, unknown>;
}

export interface AdminCompare {
  track_id: string;
  status: "ok" | "blocked";
  reason: string | null;
  annotations: AdminAnnotation[];
  engines: Record<string, AdminCompareEngine>;
}
