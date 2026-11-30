# Batched NNLS solver — short design

Date: 2026-11-30
Status: draft for approval

## Intent

Cut analysis time without changing recognition quality. Spike on the profiled
4-minute song: SciPy per-frame NNLS 30.06 s vs batched NumPy multiplicative
updates 2.70 s (11×), with identical key regions and 99.82% decoded-frame
agreement. Python is not the bottleneck (0.3% of feature time); the per-frame
SciPy solver loop is.

## Goals and gate

- Replace the per-frame `scipy.optimize.nnls` loop with one batched NumPy solve
  (multiplicative update, 50 iterations, `D.T @ D` precomputed).
- Keep the exact SciPy path selectable for the gate and debugging.
- Ship only if, on real GuitarSet audio, per-annotator medians show:
  - `key_accuracy` no lower than the exact path (strict, as before);
  - `raw_vocabulary_accuracy` no lower than exact;
  - `transition_recall` no lower than exact;
  - `false_changes_per_minute` no higher than exact.
- No engine default change; no stored-segment schema change.

## Boundaries

- `server/features.py` owns both solvers; no new dependency.
- The existing `nnls_decimate` knob stays independent and v2-only.
- Config `version` bumps once when the shipped default flips, invalidating old
  cached analyses deterministically.
- No proprietary assets; no browser changes.

## Approach

1. Add `compute_features(..., solver: str = "scipy") -> FeatureSet` with
   `"batched"` selecting the vectorized update; identical output shapes and
   sparsity/thresholding.
2. Tests: synthetic and real-audio excerpt agreement with the exact path,
   last-frame/edge behavior, finite outputs.
3. Gate: benchmark both solvers on paired GuitarSet tracks, record the four
   metric medians and timings in `docs/performance-results.md`.
4. If the gate passes, flip the shipped default to `"batched"`, bump config
   version, re-run the full suite and timing harness; otherwise keep the exact
   solver and record the decision.

## Left to the plan

Exact iteration count and fallback threshold are pinned by the spike (50);
the gate sample size and doc layout are builder decisions.
