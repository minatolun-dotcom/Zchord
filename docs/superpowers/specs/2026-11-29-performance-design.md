# Performance: cut analysis wait, then browser weight — design

Date: 2026-11-29
Status: draft for approval

## Intent and why

A 4-minute song takes 58 s with the default `legacy` engine and 42 s with `nnls_v2`,
while the locally trained `learned` engine takes 4.8 s. The user wants the app light
and fast; profiling showed the wait, not the browser bundle, is the problem. Frontend
is already 309 kB JS (100 kB gzip) and 33 kB CSS.

## Profiling evidence

| Stage (4-min song) | Time |
|---|---|
| legacy load_audio | 0.04 s |
| legacy CQT/chroma/decode | 11.52 s |
| beat_grid | 2.73 s |
| legacy key detection (NNLS features + key) | ~39.5 s |
| v2 compute_features (NNLS) | 39.44 s |
| v2 key | 0.13 s |
| v2 decode | 0.46 s |
| learned engine total | 4.76 s |

Legacy pays for NNLS features solely to detect key; v2 is dominated by NNLS.
`server.app` import 0.98 s; `torch` import 1.21 s only in opt-in engines.

## Goals

1. Legacy analysis <20 s on the profiled 4-min song; v2 <20 s; no silent quality loss.
2. **Strict key gate:** per-annotator median `key_accuracy` must be ≥ the current
   value exactly. Any drop reverts the chroma-based key path and keeps the accurate
   NNLS path — speed never buys a key-quality regression.
3. No regression beyond the existing gate: raw accuracy ≥ legacy − 0 pp for legacy's
   own changes; v2 gate unchanged.
3. Browser work only after the analysis target is measured: lazy-load admin, memoize
   the bar grid, and re-measure bundle/first paint.

## Non-goals / anti-goals

- No change to default engine (still `legacy`) or engine identities.
- No change to stored segment schema; cached analyses stay valid unless a knob changes.
- No torch import at server startup; no new runtime dependencies.
- No claiming speedups without a timed before/after on real audio.

## Constraints

- Python 3.14, NumPy 2.5.5, SciPy 1.18.1, librosa 1.0.1; React 19/Vite 6.
- GuitarSet (360 tracks) plus the 6 local songs are the real-audio corpus.
- TDD per task; full Python + web suites and web build before each commit.

## Approaches

1. **Reuse cheap features + slim NNLS (chosen).** Detect key from the CQT chroma
   legacy already computes; decimate/vectorize NNLS frames for v2. Biggest win,
   localized changes, measurable accuracy risk.
2. Share/cache intermediate features across engines — similar win, more state.
3. Promote learned engine — fastest but needs separate explicit approval and does
   not improve legacy/v2.

## How (decided)

### Stage 1 — legacy key detection

- `server/recognizer.py`: expose `compute_chroma(audio) -> (chroma, times)` used by
  `predict_chords`; `predict_chords` gains an optional precomputed-chroma argument.
- `server/engine.py`: `LegacyEngine.analyze` computes the audio and chroma **once**,
  passes them into both `predict_chords` and `_detect_key`. The monkeypatch seams in
  `tests/test_engine.py` are updated to the new signatures. A second full CQT would
  blow the <20 s target, so a signature refactor is required — not two calls.
- `server/key.py`: add `estimate_key_regions_from_chroma(chroma, times, config)` using
  the existing 24 profiles and Viterbi smoothing, without NNLS/bass chroma; keep the
  old NNLS path as the fallback named in the strict gate.
- Test: same synthetic chroma produces the same key regions through both paths within
  an agreed tolerance; full GuitarSet per-annotator key_accuracy before/after, with
  automatic revert on any drop.
- Visible-UI smoke check on the profiled song: `KeyBadge`, borrowed-chord and
  key-change flags stay consistent with the grid; no new region-level metric.

### Stage 2 — v2 NNLS speed

- `server/features.py`: `compute_features(..., nnls_decimate: int = 1)` runs NNLS on
  every Nth frame and linearly interpolates the rest, keeping output shapes identical.
  The default stays 1 for every existing caller.
- `NNLSV2Engine` alone passes `nnls_decimate = self.config.nnls_decimate` (default 4).
  `BTCEngine`, hybrid and any other callers keep 1 explicitly, with a test locking it
  in. No silent change to opt-in engines or stored reports.
- Add `TuningConfig.nnls_decimate: int = 4`, bump `version` to 3 (cache invalidation).
- Test: output shapes/finite values; benchmark raw/recall/false-change metrics before
  and after on GuitarSet; revert factor if any gate metric regresses.

### Stage 3 — browser (measurement-gated)

- `web/src/pages/Admin.tsx` lazy-loaded with `React.lazy` + `Suspense`; measure JS size.
- Memoize bar-grid derivation in `SongPage` against `currentTime` where safe.
- Re-run CDP first-viewport and bundle measurement; record deltas in a doc.

## Reproducible workload

`data/songs/48d43837b1e1e631a7bec0a9d1d333ca/audio.wav` (4:12, 9.5 MB mono WAV) is
the profiled song. A new `scripts/profile_analysis.py` times each engine from a cold
cache on that exact file and prints the stage breakdown; before/after numbers are
recorded in `docs/performance-results.md`. Timings are from this machine only — no
cross-device claims.

## Decisions recorded

- Chroma is computed once and threaded into chord prediction and key detection
  (signature refactor), not recomputed.
- Strict key gate: any per-annotator median `key_accuracy` drop reverts Stage 1.
- NNLS decimation is v2-only; all other `compute_features` callers stay at factor 1.
- Region-level key quality is checked by a visible-UI smoke test, not a new metric.
- The profiled workload and timing script are pinned above.

## What is left to the builder

Exact decimation implementation, interpolation method, and key-profile details are
left to the plan. Promotion of any engine is out of scope.
