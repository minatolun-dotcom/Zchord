import { pitchClass } from "./chords";
import { simplifySymbol } from "./simplify";
import type { ChordSegment, DisplayMode, KeyRegion, DisplaySegment } from "./types";

const CHORD_RE = /^([A-G][#b]?)(.*)$/;
const WEAK_EVIDENCE = 0.55;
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

/** Beginners get one of two triads only, with flat rather than sharp spellings. */
function beginnerChord(root: string, quality: string): string {
  const simpleRoot = FLAT_ROOTS[root] ?? root;
  return simpleRoot + (minorCore(quality) || quality.startsWith("dim") ? "m" : "");
}

function visibleChord(raw: ChordSegment, mode: DisplayMode): string {
  const parts = split(raw.chord);
  if (!parts || raw.chord === "N") return raw.chord || "N";
  if (mode === "advanced") return raw.chord;
  if (mode === "beginner") {
    // No extensions, suspensions, slash basses or seventh chords here — even
    // when the evidence for them is strong. That detail belongs to other modes.
    return beginnerChord(parts.root, parts.quality);
  }
  // Intermediate is the nine-quality view: every written suffix is folded to
  // major, m, 7, M7, dim, aug, sus2, sus4 or m7, with a canonical root spelling.
  return simplifySymbol(raw.chord);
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
  const visible = raw.map((segment) => visibleChord(segment, mode));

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
