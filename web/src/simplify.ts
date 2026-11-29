/**
 * Canonical nine-quality chord reduction, mirrored from `server/simplify.py`.
 * `tests/fixtures/simplify_cases.json` is the shared source of truth for both
 * languages. No Chord.ai code, weights or data files are used.
 */

const CANONICAL_ROOTS = [
  "C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B",
];

const ROOT_PITCH: Record<string, number> = {
  C: 0, "B#": 0, "C#": 1, Db: 1, D: 2, "D#": 3, Eb: 3, E: 4, Fb: 4,
  F: 5, "E#": 5, "F#": 6, Gb: 6, G: 7, "G#": 8, Ab: 8, A: 9,
  "A#": 10, Bb: 10, B: 11, Cb: 11,
};

const SILENCE_LABELS = new Set(["N", "NC", "X", "-", "NONE", "NO CHORD", "SILENCE"]);
const ROOT_RE = /^([A-Ga-g][#b]?)(.*)$/s;

const TOKEN_ALIASES: Record<string, string[]> = {
  min7add11: ["min7add11", "m7add11"],
  min7add13: ["min7add13", "m7add13"],
  minM13: ["minM13", "mM13"],
  minM11: ["minM11", "mM11"],
  minM9: ["minM9", "mM9"],
  minM7: ["minM7", "mM7"],
  "minadd#11": ["minadd#11", "madd#11"],
  minadd11: ["minadd11", "madd11"],
  minadd9: ["minadd9", "madd9"],
  min7b9: ["min7b9", "m7b9"],
  min7b5: ["min7b5", "m7b5"],
  min9b5: ["min9b5", "m9b5"],
  min69: ["min69", "m69"],
  min11: ["min11", "m11"],
  min13: ["min13", "m13"],
  min9: ["min9", "m9"],
  min6: ["min6", "m6"],
  min7: ["min7", "m7"],
  min: ["min", "m", "minor", "-"],
  M7sus2: ["M7sus2"],
  M7sus4: ["M7sus4"],
  M7b5: ["M7b5"],
  "M7#5": ["M7#5"],
  M7: ["M7", "maj7", "Δ7", "Δ"],
  M9: ["M9", "maj9"],
  M11: ["M11", "maj11"],
  M13: ["M13", "maj13"],
  "7sus2": ["7sus2"],
  "7sus4": ["7sus4"],
  "7addb13": ["7addb13"],
  "7add#11": ["7add#11"],
  "7add11": ["7add11"],
  "7add13": ["7add13"],
  "7b9": ["7b9"],
  "7#9": ["7#9"],
  "7b5": ["7b5"],
  "7#5": ["7#5"],
  "7": ["7", "dom7", "dom"],
  "6sus2": ["6sus2"],
  "6sus4": ["6sus4"],
  "9sus4": ["9sus4"],
  "9b5": ["9b5"],
  "9#5": ["9#5"],
  "9": ["9"],
  "11": ["11"],
  "13#5": ["13#5"],
  "13b5": ["13b5"],
  "13b9": ["13b9"],
  "13": ["13"],
  "69": ["69"],
  "6": ["6"],
  "add#11": ["add#11"],
  add11: ["add11"],
  add9: ["add9"],
  dim7: ["dim7", "o7", "°7"],
  dim: ["dim", "o", "°"],
  aug: ["aug", "+"],
  sus2: ["sus2", "2"],
  sus4: ["sus4", "4"],
  "5": ["5"],
  "-5": ["-5"],
  maj: ["maj", "M", ""],
};

const ALIAS_TO_TOKEN: Array<[string, string]> = Object.entries(TOKEN_ALIASES)
  .flatMap(([token, aliases]) => aliases.map((alias): [string, string] => [alias, token]))
  .sort((a, b) => b[0].length - a[0].length);

const REDUCED: Record<string, string> = {
  maj: "", min: "m", dim: "dim", aug: "aug", sus2: "sus2", sus4: "sus4",
  min7: "m7", min7b5: "dim", "7": "7", "6": "", min6: "m", M7: "M7",
  add9: "", dim7: "dim", "5": "", "-5": "", "7#5": "aug", "7b5": "7",
  "7b9": "7", "7#9": "7", minM7: "m", "7sus2": "sus2", "7sus4": "sus4",
  min9: "m7", "9": "7", M9: "M7", "11": "7", add11: "", minadd9: "m",
  "13": "7", minadd11: "m", "add#11": "", "minadd#11": "m",
  "6sus2": "sus2", "6sus4": "sus4", "69": "", min69: "m",
  M7sus2: "sus2", M7sus4: "sus4", min7add11: "m7", "7add11": "7",
  "7add#11": "7", "7addb13": "7", min7add13: "m7", "7add13": "7",
  M7b5: "M7", "M7#5": "aug", minM9: "m", "9sus4": "sus4",
  min9b5: "dim", min7b9: "m7", "9b5": "7", "9#5": "aug", M11: "M7",
  min11: "m7", minM11: "m", M13: "M7", min13: "m7", minM13: "m",
  "13#5": "aug", "13b5": "7", "13b9": "7",
};

function cleanSuffix(suffix: string): string {
  return suffix
    .trim()
    .replace(/♯/g, "#")
    .replace(/♭/g, "b")
    .replace(/\([^)]*\)/g, "")
    .replace(/\s+/g, "")
    .replace(/^[: _]+/, "")
    .trim();
}

function tokenFor(text: string): string | null {
  for (const [alias, token] of ALIAS_TO_TOKEN) {
    if (text === alias) return token;
  }
  return null;
}

export function simplifySymbol(raw: string): string {
  const text = (raw ?? "").trim().replace(/♯/g, "#").replace(/♭/g, "b");
  if (!text || SILENCE_LABELS.has(text.toUpperCase())) return "N";
  const match = ROOT_RE.exec(text.split("/", 1)[0]);
  if (!match) return "N";
  const root = match[1][0].toUpperCase() + match[1].slice(1);
  const pitchClass = ROOT_PITCH[root];
  if (pitchClass === undefined) return "N";
  let suffix = cleanSuffix(match[2]);
  if (suffix.startsWith("-") && suffix.length > 1) suffix = suffix.slice(1);
  const token = tokenFor(suffix);
  if (token === null) return "N";
  return CANONICAL_ROOTS[pitchClass] + REDUCED[token];
}
