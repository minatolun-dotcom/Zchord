import { pitchClass } from "./chords";
import type { ChordSegment, DisplayMode, KeyRegion, DisplaySegment } from "./types";

const CHORD_RE = /^([A-G][#b]?)(.*)$/;
const WEAK_EVIDENCE = 0.55;
const STRONG_EVIDENCE = 0.8;
const MAJOR_TRIADS = ["", null, "m", null, "m", "", null, "", null, "m", null, "dim"];
const MINOR_TRIADS = ["m", null, "dim", "", null, "m", null, "m", "", null, "", null];

export interface SimplificationEvidence {
  strengths?: number[] | null;
  keyRegions?: KeyRegion[] | null;
  bpm?: number | null;
}

function split(symbol: string): { root: string; quality: string; bass: string | null } | null {
  const [base, bass] = symbol.split("/");
  const match = CHORD_RE.exec(base);
  if (!match) return null;
  return { root: match[1], quality: match[2], bass: bass ?? null };
}

function minorCore(quality: string): boolean {
  return quality.startsWith("m") && !quality.startsWith("maj");
}

function triadCore(quality: string): string {
  if (minorCore(quality)) return "m";
  if (quality.startsWith("dim")) return "dim";
  if (quality.startsWith("aug")) return "aug";
  return "";
}

function keyAt(time: number, regions?: KeyRegion[] | null): string | null {
  return regions?.find((region) => time >= region.start && time < region.end)?.key ?? null;
}

function isDiatonic(symbol: string, key: string | null): boolean {
  if (!key) return true; // no key evidence: never force a chord into a guessed key
  const tonic = pitchClass(key);
  const parts = split(symbol);
  const root = parts ? pitchClass(parts.root) : null;
  if (tonic === null || root === null) return true;
  const table = minorCore(split(key)?.quality ?? "") ? MINOR_TRIADS : MAJOR_TRIADS;
  const expected = table[(root - tonic + 12) % 12];
  if (expected === null) return false;
  const core = triadCore(parts!.quality);
  if (core === expected) return true;
  // Dominant and suspended chords share the major core in a major key.
  if (expected === "" && ["7", "sus2", "sus4", "9", "add9"].some((q) => parts!.quality.startsWith(q))) {
    return true;
  }
  return false;
}

function visibleChord(
  raw: ChordSegment,
  mode: DisplayMode,
  evidence: SimplificationEvidence,
  strength: number,
  beatSeconds: number,
): string {
  const parts = split(raw.chord);
  if (!parts || raw.chord === "N") return raw.chord || "N";
  if (mode === "advanced") return raw.chord;

  const durationBeats = Math.max(0, raw.end - raw.start) / beatSeconds;
  const longEnough = durationBeats >= (mode === "beginner" ? 1 : 0.5);
  const key = keyAt(raw.start, evidence.keyRegions);
  const diatonic = isDiatonic(raw.chord, key);
  // Beginners only keep a seventh/suspension with real key evidence; a bare
  // high similarity score without key context is not enough.
  const harmonicContext = key !== null;
  const strong = strength >= (mode === "beginner" ? STRONG_EVIDENCE : 0.7);

  let chord = parts.root + triadCore(parts.quality);
  if (strong && longEnough && harmonicContext && diatonic) {
    // Keep a genuinely supported extension/suspension; do not promote weak guesses.
    if (mode === "beginner" && ["7", "maj7", "m7", "sus2", "sus4"].includes(parts.quality)) {
      chord = raw.chord.split("/")[0];
    } else if (mode === "intermediate") {
      chord = raw.chord.split("/")[0];
    }
  }
  // Intermediate keeps important bass movement only with clear bass evidence.
  if (mode === "intermediate" && parts.bass && strong && longEnough) {
    chord += `/${parts.bass}`;
  }
  return chord;
}

/** Normalized identity: enharmonic roots/basses collapse, detail is retained. */
export function chordIdentity(symbol: string): string {
  if (!symbol || symbol === "N") return "N";
  const parts = split(symbol);
  if (!parts) return symbol;
  const root = pitchClass(parts.root);
  const bass = parts.bass ? pitchClass(parts.bass) : null;
  return `${root ?? parts.root}:${parts.quality}${bass === null ? "" : `/${bass}`}`;
}

/**
 * Map raw, detailed predictions to one musician-friendly representation.
 * Raw segments are never mutated, so switching mode needs no re-analysis.
 */
export function simplifySegments(
  raw: ChordSegment[],
  mode: DisplayMode,
  evidence: SimplificationEvidence = {},
): DisplaySegment[] {
  const beatSeconds = evidence.bpm && evidence.bpm > 0 ? 60 / evidence.bpm : 0.5;
  const visible = raw.map((segment, index) => {
    const value = evidence.strengths?.[index] ?? segment.confidence;
    const strength = Number.isFinite(value) ? Math.min(1, Math.max(0, value)) : 0;
    return visibleChord(segment, mode, evidence, strength, beatSeconds);
  });

  let effectiveIdentity: string | null = null;
  return raw.map((segment, index) => {
    const strength = evidence.strengths?.[index] ?? segment.confidence;
    const uncertain = !Number.isFinite(strength) || strength < WEAK_EVIDENCE;
    const chord = visible[index];
    const identity = chordIdentity(chord);
    const previous = index > 0 ? chordIdentity(visible[index - 1]) : null;
    const next = index < raw.length - 1 ? chordIdentity(visible[index + 1]) : null;
    const isolated = uncertain && previous !== null && identity !== previous && next === previous;
    const startsPhrase = index === 0 || (!isolated && identity !== effectiveIdentity);
    if (!isolated) effectiveIdentity = identity;
    return {
      ...segment,
      chord,
      simplified: chord !== segment.chord,
      uncertain,
      startsPhrase,
      inversion: null,
      borrowed: false,
      keyChange: false,
    };
  });
}
