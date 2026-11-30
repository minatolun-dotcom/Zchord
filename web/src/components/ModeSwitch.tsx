import { pitchClass, transposeChord } from "../chords";
import { simplifySymbol } from "../simplify";
import type { ChordSegment, DisplayMode, KeyRegion } from "../types";

export type { DisplayMode } from "../types";

const CHORD_RE = /^([A-G][#b]?)(.*)$/;

// Scale-degree triples for the 12 semitones; null means out of key.
const MAJOR_TRIADS = ["", null, "m", null, "m", "", null, "", null, "m", null, "dim"];
const MINOR_TRIADS = ["m", null, "dim", "", null, "m", null, "m", "", null, "", null];

function splitChord(symbol: string): { root: string; quality: string; bass?: string } | null {
  const [base, bass] = symbol.split("/");
  const match = CHORD_RE.exec(base);
  if (!match) return null;
  return { root: match[1], quality: match[2], bass };
}

/** Map one rich stored chord to a mode's visible symbol, never re-analysing audio. */
export function mapChordForMode(
  symbol: string,
  mode: DisplayMode,
): { chord: string; simplified: boolean } {
  const SILENCE = ["N", "NC", "X", "-", "NONE", "NO CHORD", "SILENCE"];
  if (!symbol || SILENCE.includes(symbol.toUpperCase())) {
    return { chord: "N", simplified: false };
  }
  const parts = splitChord(symbol);
  if (!parts) return { chord: symbol, simplified: false };

  const { root, quality, bass } = parts;
  let visibleQuality = quality;
  let simplified = false;

  if (mode === "intermediate") {
    const simple = simplifySymbol(symbol);
    return {
      chord: simple,
      simplified: simple !== root + quality || bass !== undefined,
    };
  }
  if (mode === "beginner" && quality !== "" && quality !== "m") {
    visibleQuality = quality.startsWith("dim") ? "m" : minorCore(quality) ? "m" : "";
    simplified = true;
  }

  let chord = root + visibleQuality;
  if (bass !== undefined) {
    if (mode === "advanced") chord += `/${bass}`;
    else simplified = true;
  }
  return { chord, simplified };
}

function minorCore(quality: string): boolean {
  return quality.startsWith("m") && !quality.startsWith("maj");
}

function isMinorKey(key: string): boolean {
  return minorCore(splitChord(key)?.quality ?? "");
}

function coreQuality(quality: string): string {
  if (quality.startsWith("dim")) return "dim";
  if (minorCore(quality)) return "m";
  // Augmented triads are not diatonic in either natural mode.
  if (quality.startsWith("aug")) return "aug";
  // Suspended chords have no third; judge them by their diatonic major core.
  if (quality.startsWith("sus")) return "";
  return "";
}

export function keyAt(time: number, regions?: KeyRegion[] | null): string | null {
  if (!regions?.length) return null;
  return (
    regions.find((region) => time >= region.start && time < region.end)?.key ?? null
  );
}

function isDiatonic(chord: string, key: string): boolean {
  const parts = splitChord(chord);
  const tonic = pitchClass(key);
  if (!parts || tonic === null) return true;
  const root = pitchClass(parts.root);
  if (root === null) return true;
  const triads = isMinorKey(key) ? MINOR_TRIADS : MAJOR_TRIADS;
  const expected = triads[(root - tonic + 12) % 12];
  return expected !== null && coreQuality(parts.quality) === expected;
}

export interface ChordFlags {
  inversion: string | null;
  borrowed: boolean;
  keyChange: boolean;
}

/** Advanced-only evidence: inversion, borrowed chord and key-change boundary. */
export function advancedChordFlags(
  segment: Pick<ChordSegment, "chord" | "bass" | "start">,
  regions?: KeyRegion[] | null,
  previousKey?: string | null,
  semitones = 0,
): ChordFlags {
  const parts = splitChord(segment.chord);
  const root = parts ? pitchClass(parts.root) : null;
  const bass = segment.bass ?? parts?.bass ?? null;
  const bassPitch = bass ? pitchClass(bass) : null;
  const key = keyAt(segment.start, regions);
  // Keep the stored spelling when untransposed; only respell when pitch actually moves.
  const bassLabel =
    bass && bassPitch !== null && semitones !== 0 ? transposeChord(bass, semitones) : bass;
  return {
    inversion:
      bass && bassPitch !== null && root !== null && bassPitch !== root ? bassLabel : null,
    borrowed: Boolean(parts && key && !isDiatonic(segment.chord, key)),
    keyChange: Boolean(previousKey && key && previousKey !== key),
  };
}

const MODES: { id: DisplayMode; label: string; hint: string }[] = [
  { id: "beginner", label: "Beginner", hint: "Major and minor chords only" },
  { id: "intermediate", label: "Intermediate", hint: "Sevenths, suspensions and altered triads" },
  { id: "advanced", label: "Advanced", hint: "Bass notes, add9, borrowed chords and key changes" },
];

export default function ModeSwitch({
  mode,
  onChange,
}: {
  mode: DisplayMode;
  onChange: (mode: DisplayMode) => void;
}) {
  return (
    <div className="mode-switch" role="group" aria-label="Chord detail">
      <span className="mode-switch-label">Chord detail</span>
      {MODES.map((item) => (
        <button
          key={item.id}
          type="button"
          className={mode === item.id ? "is-active" : ""}
          aria-pressed={mode === item.id}
          title={item.hint}
          onClick={() => onChange(item.id)}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}
