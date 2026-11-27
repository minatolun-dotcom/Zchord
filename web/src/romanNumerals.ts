import { pitchClass } from "./chords";

const CHORD_RE = /^([A-G][#b]?)(.*)$/;

/** Mirror of the backend's bounded meter confidence threshold; below it, no UI marker. */
export const METER_CONFIDENCE_THRESHOLD = 0.35;

/** Natural minor scale pitch classes, in scale-degree order. */
const MINOR_SCALE = [0, 2, 3, 5, 7, 8, 10];
const MINOR_ROMAN = ["i", "ii°", "III", "iv", "v", "VI", "VII"];
const MAJOR_SCALE = [0, 2, 4, 5, 7, 9, 11];
const MAJOR_ROMAN = ["I", "ii", "iii", "IV", "V", "vi", "vii°"];

/**
 * Roman numeral for a displayed chord relative to the detected key, e.g. "Am"
 * in key "C" is "vi". Returns the stored chord itself when key evidence is
 * missing, so a guess never replaces an honest label.
 */
export function romanFor(chord: string, key: string | null): string {
  const keyName = key?.trim() ?? "";
  if (!keyName) return chord;
  const chordBase = (chord.split("/")[0] ?? chord).trim();
  const chordMatch = CHORD_RE.exec(chordBase);
  const keyMatch = CHORD_RE.exec(keyName);
  if (!chordMatch || !keyMatch) return chord;
  const chordRoot = pitchClass(chordMatch[1]);
  const keyRoot = pitchClass(keyMatch[1]);
  if (chordRoot === null || keyRoot === null) return chord;
  const quality = chordMatch[2] ?? "";
  const keyQuality = keyMatch[2] ?? "";
  const minorKey = /^m/.test(keyQuality) && !keyQuality.startsWith("maj");
  const minorChord = /^m/.test(quality) && !quality.startsWith("maj");
  const scale = minorKey ? MINOR_SCALE : MAJOR_SCALE;
  const numerals = minorKey ? MINOR_ROMAN : MAJOR_ROMAN;
  const degree = scale.indexOf((chordRoot - keyRoot + 12) % 12);
  if (degree < 0) return chord;
  const numeral = numerals[degree];
  // Minor triads lowercase their degree; the leading tone of a minor key stays "VII".
  return minorChord && !minorKey ? numeral.toLowerCase() : numeral;
}
