const ROOTS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];
const INTERVALS: Record<string, number[]> = {
  "": [0, 4, 7],
  m: [0, 3, 7],
  "7": [0, 4, 7, 10],
  M7: [0, 4, 7, 11],
  dim: [0, 3, 6],
  aug: [0, 4, 8],
  sus2: [0, 2, 7],
  sus4: [0, 5, 7],
  m7: [0, 3, 7, 10],
};
const OPEN = [4, 9, 2, 7, 11, 4]; // E A D G B E as pitch classes

export function localVoicing(symbol: string): (number | null)[] | null {
  const rootName = ROOTS.find((root) => symbol.startsWith(root));
  if (!rootName) return null;
  const quality = symbol.slice(rootName.length);
  const intervals = INTERVALS[quality];
  if (!intervals) return null;
  const target = new Set(
    intervals.map((interval) => (ROOTS.indexOf(rootName) + interval) % 12),
  );
  type State = { key: [number, number, number, number]; assignment: number[] };
  let dp = new Map<string, State>();
  dp.set("", { key: [0, 0, 0, 0], assignment: [] });
  for (let string = 0; string < 6; string++) {
    const next = new Map<string, State>();
    for (const state of dp.values()) {
      const choices: (number | null)[] = [null];
      for (let fret = 0; fret <= 12; fret++) {
        if (target.has((OPEN[string] + fret) % 12)) choices.push(fret);
      }
      for (const fret of choices) {
        const played = fret !== null;
        const key: [number, number, number, number] = [
          Math.max(state.key[0], played ? fret : 0),
          state.key[1] + (played && string < 2 ? 1 : 0),
          state.key[2] + (played ? fret : 0),
          state.key[3] + (fret ?? -1),
        ];
        const assignment = [...state.assignment, fret ?? -1];
        const signature = [...target].sort((a, b) => a - b).join(",");
        const coveredKey = `${signature}:${assignment.filter((value) => value >= 0).length}`;
        const existing = next.get(coveredKey);
        if (!existing || key.join(",") < existing.key.join(",")) {
          next.set(coveredKey, { key, assignment });
        }
      }
    }
    dp = next;
  }
  const best = [...dp.values()].sort((a, b) => a.key.join(",").localeCompare(b.key.join(",")))[0];
  if (!best) return null;
  return best.assignment.map((fret) => (fret < 0 ? null : fret));
}
