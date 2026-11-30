// Faithful port of server.theory.voicing() with its default E A D G B E tuning.
const ROOT_PITCH: Record<string, number> = {
  C: 0, "B#": 0, "C#": 1, Db: 1, D: 2, "D#": 3, Eb: 3, E: 4, Fb: 4, F: 5,
  "E#": 5, "F#": 6, Gb: 6, G: 7, "G#": 8, Ab: 8, A: 9, "A#": 10, Bb: 10, B: 11, Cb: 11,
};
const INTERVALS: Record<string, number[]> = {
  "": [0, 4, 7],
  m: [0, 3, 7],
  "7": [0, 4, 7, 10],
  maj7: [0, 4, 7, 11],
  M7: [0, 4, 7, 11],
  m7: [0, 3, 7, 10],
  sus2: [0, 2, 7],
  sus4: [0, 5, 7],
  dim: [0, 3, 6],
  aug: [0, 4, 8],
  add9: [0, 4, 7, 14],
};
const OPEN = [4, 9, 2, 7, 11, 4]; // E A D G B E as pitch classes
const ROOTS = Object.keys(ROOT_PITCH).sort((a, b) => b.length - a.length);

type SortKey = {
  maxFret: number;
  lowCount: number;
  totalFret: number;
  assignment: number[];
};

type State = { key: SortKey; assignment: number[]; covered: Set<number> };

function keyLess(a: SortKey, b: SortKey): boolean {
  if (a.maxFret !== b.maxFret) return a.maxFret < b.maxFret;
  if (a.lowCount !== b.lowCount) return a.lowCount < b.lowCount;
  if (a.totalFret !== b.totalFret) return a.totalFret < b.totalFret;
  for (let index = 0; index < a.assignment.length; index++) {
    if (a.assignment[index] !== b.assignment[index]) return a.assignment[index] < b.assignment[index];
  }
  return false;
}

function coverageKey(covered: Set<number>): string {
  return [...covered].sort((a, b) => a - b).join(",");
}

/** Lowest fret voicing covering every chord tone; null = muted string. */
export function localVoicing(symbol: string): (number | null)[] | null {
  const count = OPEN.length;
  if (symbol === "N") return Array<number | null>(count).fill(null);
  const rootName = ROOTS.find((root) => symbol.startsWith(root));
  if (!rootName) return null;
  const quality = symbol.slice(rootName.length);
  const intervals = INTERVALS[quality];
  if (!intervals) return null;
  const root = ROOT_PITCH[rootName];
  const target = new Set(intervals.map((interval) => (root + interval) % 12));
  const targetKey = coverageKey(target);

  let dp = new Map<string, State>();
  dp.set("", {
    key: { maxFret: 0, lowCount: 0, totalFret: 0, assignment: [] },
    assignment: [],
    covered: new Set(),
  });
  for (let index = 0; index < count; index++) {
    const openPitch = OPEN[index];
    const choices: (number | null)[] = [null];
    for (let fret = 0; fret <= 12; fret++) {
      if (target.has((openPitch + fret) % 12)) choices.push(fret);
    }
    const upcoming = new Map<string, State>();
    for (const state of dp.values()) {
      for (const fret of choices) {
        const played = fret !== null;
        const pitch = played ? (openPitch + fret) % 12 : -1;
        const covered = new Set(state.covered);
        if (played) covered.add(pitch);
        const key: SortKey = {
          maxFret: Math.max(state.key.maxFret, played ? fret : 0),
          lowCount: state.key.lowCount + (played && index < 2 ? count - index : 0),
          totalFret: state.key.totalFret + (played ? fret : 0),
          assignment: [...state.key.assignment, fret ?? -1],
        };
        const nextKey = coverageKey(covered);
        const existing = upcoming.get(nextKey);
        if (!existing || keyLess(key, existing.key)) {
          upcoming.set(nextKey, { key, assignment: key.assignment, covered });
        }
      }
    }
    dp = upcoming;
  }
  const best = dp.get(targetKey);
  if (!best) return null;
  return best.assignment.map((fret) => (fret < 0 ? null : fret));
}
