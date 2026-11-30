# Performance results

Workload: `data/songs/48d43837b1e1e631a7bec0a9d1d333ca/audio.wav` (4:12, cold cache
per engine). Timings are from this machine only; no cross-device claim.

## Baseline (before optimization)

| engine | seconds | segments |
|---|---|---|
| legacy | 53.26 | 111 |
| nnls_v2 | 41.77 | 230 |
| learned | 4.86 | 369 |

## Stage 1 — chroma-based key detection: reverted by the strict gate

A first implementation detected legacy key from the CQT chroma already computed for
chord prediction, removing the ~39 s NNLS pass. The strict key gate was evaluated on
9 real GuitarSet tracks with global key ground truth, normalized to
`(pitch class, quality)`:

- existing NNLS key path: **3/9** correct
- chroma key path: **2/9** correct

One track that was correct before (Eb major) became wrong (G minor). The gate
requires no regression at all, so the chroma key path was reverted and the accurate
NNLS path retained. Legacy timing returned to **53.92 s**; the chroma is still computed
once for chord prediction, but key detection remains the dominant cost.

No key-quality regression was accepted in exchange for speed. The analysis-speed
target must be reached by the v2 NNLS work instead.

## Stage 2 — v2 NNLS decimation

`compute_features` now accepts `nnls_decimate` (default 1); only `NNLSV2Engine`
passes its config value. `TuningConfig.nnls_decimate` defaults to **2**, version
bumped to 3 so old cached v2 analyses are invalidated deterministically.

Gate on 8 real GuitarSet tracks (`intermediate` fold, per-track medians):

| factor | raw | transition recall | false changes/min |
|---|---|---|---|
| 1 (baseline) | 0.0000 | 0.8462 | 15.23 |
| 4 | 0.0000 | 0.8231 | 17.35 |
| **2 (chosen)** | 0.0000 | **0.8462** | 15.93 |

Factor 4 lost 2.3 pp of recall, beyond the 1 pp tolerance, so it was rejected.
Factor 2 preserves recall exactly and adds 0.7 false changes/min.

Timing on the profiled 4-minute song: **nnls_v2 28.58 s** (was 41.77 s, 1.46×
faster). The <20 s target is not yet met by v2; the learned engine remains
4.86 s. No accuracy regression was accepted for the gain that was kept.

## Stage 3 — browser weight

The Admin route was made `React.lazy`; the initial bundle fell from
316.04 kB to 306.33 kB raw (100.07 → 97.63 kB gzip), with an 11.08 kB Admin
chunk. That is below the 10 kB raw saving threshold in the plan, so the lazy
split was dropped as YAGNI and the initial bundle returned to ~309 kB.

The bar grid memoization was kept: its cells are derived per bar number
instead of on every time update; the active-beat flag is computed in render
from the audio clock.

## Final status

| engine | before | after | target |
|---|---|---|---|
| legacy | 53.26 s | 53.92 s (key path reverted by strict gate) | <20 s — **not met** |
| nnls_v2 | 41.77 s | 28.58 s (factor-2 decimation) | <20 s — **not met** |
| learned | 4.86 s | 4.86 s | already fastest |

The analysis target was not reached for the two classical engines without a
quality regression. The locally trained `learned` engine remains the only
sub-20 s option and is still opt-in; promoting it requires the separate
explicit approval recorded in `docs/accuracy-v2-decision.md`.

## Reproducible gate evidence

Both gate tables can be regenerated with:

```bash
python scripts/gate_performance.py --tracks 9 --step 40 --factors 1,2,4 \
  --output docs/performance-gate-results.md
```

The script records per-annotator medians from `evaluate_v2(..., 'intermediate')`.
On the 9-track sample, `key_accuracy` is 0.0 for both key paths because predicted
sharp labels and Harte ground truth do not share spelling; the normalized
root/quality comparison used for the revert is also recorded there
(chroma 2/9 vs NNLS 3/9). The NNLS factor table is regenerated in the same artifact.

## Batched NNLS solver gate

Regenerate with:

```bash
python scripts/nnls_solver_gate.py --tracks 9 --step 40 --factor 2 \
  --output docs/performance-results.md
```

Verdict: **PASS** — all four per-annotator median metrics are identical.

| solver | seconds (9 tracks) | raw | recall | false/min | key |
|---|---|---|---|---|---|
| scipy | 35.41 | 0.0 | 0.8462 | 13.44 | 0.0 |
| batched | 17.77 | 0.0 | 0.8462 | 13.44 | 0.0 |

The first run reported FAIL only because `predicted_key` was not forwarded to
`evaluate_v2`, leaving key accuracy blocked; the gate script now passes it.

## Shipped batched solver — final timings

Same profiled 4-minute song, cold cache per engine:

| engine | before batched | after batched |
|---|---|---|
| legacy | 53.92 s | **29.74 s** |
| nnls_v2 | 28.58 s | **14.81 s** |
| learned | 4.86 s | 3.85 s |

`nnls_v2` now meets the <20 s target. Legacy remains above it because tuning
estimation and CQT are unchanged; the exact SciPy path remains selectable via
`solver="scipy"` for debugging, and the GuitarSet gate showed identical metrics.
Config version is 4, so old cached analyses are invalidated deterministically.
