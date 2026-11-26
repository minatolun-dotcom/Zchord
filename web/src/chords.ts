const PITCHES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const ROOT: Record<string, number> = {
  C: 0, "B#": 0, "C#": 1, Db: 1, D: 2, "D#": 3, Eb: 3, E: 4, Fb: 4,
  F: 5, "E#": 5, "F#": 6, Gb: 6, G: 7, "G#": 8, Ab: 8, A: 9, "A#": 10,
  Bb: 10, B: 11, Cb: 11,
};

const CHORD_RE = /^([A-G][#b]?)(.*)$/;

/** Root semitone (0–11) of a chord symbol; null for silence or unreadable symbols. */
export function pitchClass(symbol: string): number | null {
  const match = CHORD_RE.exec(symbol);
  if (!match) return null;
  return ROOT[match[1]] ?? null;
}

function transposePart(symbol: string, semitones: number): string {
  const match = CHORD_RE.exec(symbol);
  if (!match) return symbol;
  const pitch = ROOT[match[1]];
  if (pitch === undefined) return symbol;
  return PITCHES[(pitch + semitones + 120) % 12] + match[2];
}

/** Move a chord by semitones, transposing the bass of a slash chord too. */
export function transposeChord(symbol: string, semitones: number): string {
  if (!symbol || symbol === "N") return "N";
  return symbol.split("/").map((part) => transposePart(part, semitones)).join("/");
}
