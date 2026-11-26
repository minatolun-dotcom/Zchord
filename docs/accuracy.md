# Accuracy report

**Status: not measured — benchmark not installed.** `server.benchmark.ensure_benchmark()`
raises `BenchmarkUnavailable` until `scripts/setup.sh` has downloaded the annotations
with network access. No accuracy numbers are recorded in this file yet; synthetic
`.lab` fixtures in `tests/test_benchmark.py` verify the metric code and are not
measurements.

| dataset | tracks | duration-weighted accuracy | median boundary error (ms) | p90 boundary error (ms) |
| --- | ---: | ---: | ---: | ---: |
| Isophonics: The Beatles chord annotations | — | — | — | — |

## Ground truth

- Isophonics / The Beatles MIREX-style chord annotations, C4DM; source URL, hash and
  attribution in `THIRD_PARTY_NOTICES.md`.
- Setup unpacks the 180 `chordlab/` `.lab` files into `data/benchmark/annotations/`. Audio is not part
  of the annotation archive; real runs need the matching CD rips provided locally.
- Labels are normalized to the app's v1 vocabulary (12 sharp roots plus `N`) from both
  scale-degree and semitone-interval conventions before scoring; unsupported qualities
  fold to the nearest supported quality.

## Metric definitions

- **Duration-weighted accuracy:** over the intersection of predicted and annotated
  timelines, the fraction of seconds where the normalized chord symbols agree.
  Time covered by only one timeline is excluded, not counted as wrong.
- **Boundary errors:** for each annotated chord change after the first segment, the
  absolute difference in milliseconds between the annotation start and the nearest
  predicted segment start. Median/p90 use NumPy's default linear interpolation.
  If there are no predicted starts or no annotated changes, both values are `0.0`
  and must be read as "no boundary evidence", not as perfect timing.
- `evaluate()` accepts a single `.lab` file or a directory of `.lab` files; `tracks`
  counts the files scored. For per-track predictions, call `evaluate()` once per track.

## Targets (from the design spec; not yet confirmed)

- Duration-weighted accuracy ≥ 80%.
- Median boundary error < 100 ms on clean acoustic tracks.
- Messier mixes reported separately, never hidden.

## How to fill this table

1. Run `bash scripts/setup.sh` with network access; confirm `.lab` files exist under
   `data/benchmark/annotations/`.
2. For each annotated track, recognize the matching local audio through the app's
   analysis pipeline and call `evaluate(segments, track_lab_path)`.
3. Aggregate duration-weighted accuracy across tracks by total correct/comparable
   seconds and pool all boundary errors before computing median/p90. Record the exact
   track list and any targets not met here.
