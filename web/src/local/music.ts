import { FEATURE, QUALITIES, ROOTS } from "./features";

export interface LocalSegment {
  start: number;
  end: number;
  chord: string;
  confidence: number;
}

export interface KeyRegion {
  start: number;
  end: number;
  key: string;
  confidence: number;
}

const STEP = (FEATURE.groupHop * FEATURE.hopLength) / FEATURE.sampleRate;
const MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88];
const MINOR = [6.33, 2.68, 3.52, 5.38, 2.6, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17];

function correlation(a: number[], b: number[]): number {
  const meanA = a.reduce((sum, value) => sum + value, 0) / a.length;
  const meanB = b.reduce((sum, value) => sum + value, 0) / b.length;
  let numerator = 0;
  let denA = 0;
  let denB = 0;
  for (let i = 0; i < a.length; i++) {
    const x = a[i] - meanA;
    const y = b[i] - meanB;
    numerator += x * y;
    denA += x * x;
    denB += y * y;
  }
  return numerator / Math.sqrt(Math.max(1e-12, denA * denB));
}

export function estimateKey(
  symbols: string[],
  step: number = STEP,
): { key: string | null; regions: KeyRegion[] } {
  const histogram = new Array(12).fill(0);
  for (const symbol of symbols) {
    // Match a canonical root plus a decoded quality so "C7"/"Cm"/"F#m7"
    // all contribute to their root instead of being silently ignored.
    const root = ROOTS.find(
      (candidate) => symbol.startsWith(candidate) && QUALITIES.includes(symbol.slice(candidate.length) as (typeof QUALITIES)[number]),
    );
    if (root) histogram[ROOTS.indexOf(root)] += 1;
  }
  if (!histogram.some(Boolean)) return { key: null, regions: [] };
  let bestKey = ROOTS[0];
  let bestScore = -Infinity;
  for (let tonic = 0; tonic < 12; tonic++) {
    for (const [profile, suffix] of [[MAJOR, ""], [MINOR, "m"]] as const) {
      const rotated = profile.map((_, index) => histogram[(tonic + index) % 12]);
      const score = correlation(rotated, profile);
      if (score > bestScore) {
        bestScore = score;
        bestKey = ROOTS[tonic] + suffix;
      }
    }
  }
  const end = symbols.length * step;
  return {
    key: bestKey,
    regions: [{ start: 0, end, key: bestKey, confidence: Math.max(0, Math.min(1, bestScore)) }],
  };
}

export function estimateBeats(features: Float32Array): number[] {
  const bands = FEATURE.nMels;
  const frames = FEATURE.groupFrames;
  const steps = features.length / (bands * frames);
  if (steps < 4) return [];
  const envelope = new Float64Array(steps);
  for (let step = 1; step < steps; step++) {
    let flux = 0;
    for (let band = 0; band < bands; band++) {
      for (let frame = 0; frame < frames; frame++) {
        const index = (step * bands + band) * frames + frame;
        const previous = ((step - 1) * bands + band) * frames + frame;
        flux += Math.max(0, features[index] - features[previous]);
      }
    }
    // Compress the flux so a strong accent does not overwhelm a weak one;
    // otherwise alternating accents are heard as half tempo.
    envelope[step] = Math.sqrt(flux);
  }
  const mean = envelope.reduce((sum, value) => sum + value, 0) / envelope.length;
  const scores: { lag: number; score: number }[] = [];
  for (let lag = 2; lag <= Math.min(16, Math.floor(steps / 2)); lag++) {
    let score = 0;
    for (let i = lag; i < envelope.length; i++) score += (envelope[i] - mean) * (envelope[i - lag] - mean);
    scores.push({ lag, score: score / Math.sqrt(lag) });
  }
  const bestScore = Math.max(...scores.map((item) => item.score));
  // Prefer the smallest near-maximal lag so multiples of the true period do
  // not halve the detected tempo.
  const bestLag = scores.find((item) => item.score >= bestScore * 0.9)?.lag ?? 4;
  const beatStep = Math.max(2, bestLag);
  let bestPhase = 0;
  let bestEnergy = -Infinity;
  for (let phase = 0; phase < beatStep; phase++) {
    let energy = 0;
    for (let i = phase; i < envelope.length; i += beatStep) energy += envelope[i];
    if (energy > bestEnergy) {
      bestEnergy = energy;
      bestPhase = phase;
    }
  }
  const beats: number[] = [];
  for (let i = bestPhase; i < steps; i += beatStep) beats.push(i * STEP);
  return beats;
}

export function estimateMeter(beats: number[], segments: LocalSegment[]): string | null {
  if (beats.length < 8) return null;
  const changes = segments.slice(1).map((segment) => segment.start);
  const score = (perBar: number) =>
    changes.filter((time) => {
      const index = beats.findIndex((beat) => Math.abs(beat - time) <= 0.25);
      return index >= 0 && index % perBar === 0;
    }).length;
  return score(4) >= score(3) ? "4/4" : "3/4";
}

export function buildLocalSegments(
  symbols: string[],
  beats: number[],
  bpm: number | null,
): LocalSegment[] {
  if (!symbols.length) return [];
  const beatSeconds = bpm && bpm > 0 ? 60 / bpm : 0.5;
  // server.segments.stabilize_labels: drop one-frame blips with a 2-of-3 filter.
  const stabilized = symbols.map((symbol, index) =>
    index > 0 && index < symbols.length - 1 &&
    symbols[index - 1] === symbols[index + 1] && symbol !== symbols[index - 1]
      ? symbols[index - 1]
      : symbol,
  );
  const runs: { symbol: string; start: number; end: number }[] = [];
  stabilized.forEach((symbol, index) => {
    const start = index * STEP;
    const end = (index + 1) * STEP;
    const last = runs.at(-1);
    if (last && last.symbol === symbol) last.end = end;
    else runs.push({ symbol, start, end });
  });
  const minDuration = Math.max(0.1, 0.5 * beatSeconds);
  let merged = runs;
  let changed = true;
  while (changed && merged.length > 1) {
    changed = false;
    for (let index = merged.length - 1; index >= 0; index--) {
      if (merged[index].end - merged[index].start >= minDuration) continue;
      if (index === 0) merged[1] = { ...merged[1], symbol: merged[0].symbol, start: merged[0].start };
      else merged[index - 1] = { ...merged[index - 1], end: merged[index].end };
      merged.splice(index, 1);
      changed = true;
      break;
    }
  }
  const snap = (time: number) => {
    const nearest = beats.reduce<number | null>(
      (best, beat) => (best === null || Math.abs(beat - time) < Math.abs(best - time) ? beat : best),
      null,
    );
    return nearest !== null && Math.abs(nearest - time) <= 0.25 * beatSeconds ? nearest : time;
  };
  const result = merged.map((run) => ({
    start: snap(run.start),
    end: snap(run.end),
    chord: run.symbol,
    confidence: 0,
  }));
  for (let index = 1; index < result.length; index++) {
    if (result[index].start <= result[index - 1].start) {
      result[index].start = result[index - 1].start + STEP;
    }
  }
  if (result.length) {
    result[result.length - 1].end = Math.max(result[result.length - 1].end, symbols.length * STEP);
  }
  return result;
}

export function bpmFromBeats(beats: number[]): number | null {
  if (beats.length < 2) return null;
  const gaps = beats.slice(1).map((beat, index) => beat - beats[index]).filter((gap) => gap > 0);
  if (!gaps.length) return null;
  gaps.sort((a, b) => a - b);
  return Math.round(60 / gaps[Math.floor(gaps.length / 2)]);
}
