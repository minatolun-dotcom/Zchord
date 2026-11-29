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
