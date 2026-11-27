import { pitchClass } from "./chords";
import type { ChordSegment, DisplayMode, KeyRegion, DisplaySegment } from "./types";

const CHORD_RE = /^([A-G][#b]?)(.*)$/;
const WEAK_EVIDENCE = 0.55;
const MAJOR_TRIADS = ["", null, "m", null, "m", "", null, "", null, "m", null, "dim"];
const MINOR_TRIADS = ["m", null, "dim", "", null, "m", null, "m", "", null, "", null];
const FLAT_ROOTS: Record<string, string> = {
  "C#": "Db", "D#": "Eb", "F#": "Gb", "G#": "Ab", "A#": "Bb",
};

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

/** Beginners get one of two triads only, with flat rather than sharp spellings. */
function beginnerChord(root: string, quality: string): string {
  const simpleRoot = FLAT_ROOTS[root] ?? root;
  return simpleRoot + (minorCore(quality) || quality.startsWith("dim") ? "m" : "");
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
  if (mode === "beginner") {
    // No extensions, suspensions, slash basses or seventh chords here — even
    // when the evidence for them is strong. That detail belongs to other modes.
    return beginnerChord(parts.root, parts.quality);
  }

  const durationBeats = Math.max(0, raw.end - raw.start) / beatSeconds;
  const longEnough = durationBeats >= 0.5;
  const key = keyAt(raw.start, evidence.keyRegions);
  const diatonic = isDiatonic(raw.chord, key);
  // Intermediate keeps extensions only with real key evidence; a bare high
  // similarity score without key context is not enough.
  const harmonicContext = key !== null;
  const strong = strength >= 0.7;

  let chord = parts.root + triadCore(parts.quality);
  if (strong && longEnough && harmonicContext && diatonic) {
    // Keep a genuinely supported extension/suspension; do not promote weak guesses.
    chord = raw.chord.split("/")[0];
  }
  // Intermediate keeps important bass movement only with clear bass evidence.
  if (parts.bass && strong && longEnough) {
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
