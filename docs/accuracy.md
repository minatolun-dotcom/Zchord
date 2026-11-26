# Accuracy report

**Status: BLOCKED — NO MATCHING AUDIO.** No accuracy numbers are recorded here, and
none may be inferred from the synthetic fixtures in `tests/test_benchmark.py`.
Isophonics distributes chord annotations but **not** the corresponding Beatles
recordings, and no matching local audio exists in this worktree (`data/songs/` is
empty; `data/benchmark/` is absent). `server.benchmark.ensure_benchmark()` therefore
also raises `BenchmarkUnavailable` here because the annotation archive has not been
downloaded into this worktree.

This is a milestone we could not verify, not a result. It will remain blocked until
someone supplies legally held audio that matches the annotations and runs the exact
command below.

| dataset | tracks | duration-weighted accuracy | median boundary error (ms) | p90 boundary error (ms) |
| --- | ---: | ---: | ---: | ---: |
| Isophonics: The Beatles chord annotations | — (blocked: no matching audio) | — | — | — |

## Ground truth

- Isophonics / The Beatles MIREX-style chord annotations, C4DM; source URL, hash and
  attribution in `THIRD_PARTY_NOTICES.md`.
- `scripts/setup.sh` unpacks the 180 `chordlab/` `.lab` files into
  `data/benchmark/annotations/`. Audio is not part of the annotation archive; real
  runs need the matching CD rips provided locally by the user.
- Labels are normalized to the app's v1 vocabulary (12 sharp roots plus `N`) from both
  scale-degree and semitone-interval conventions before scoring; unsupported qualities
  fold to the nearest supported quality.

## Metric definitions

- **Duration-weighted accuracy:** `correct_seconds / total_annotated_seconds`.
  Every second covered by an annotation is in the denominator; annotated time with
  no prediction (a gap) counts as incorrect. Prediction-only time outside annotation
  coverage is ignored. Metrics are annotated-coverage accuracy, not intersection-only
  accuracy, so missing predictions cannot inflate the score.
- **Boundary errors:** candidates are starts of predicted segments whose chord differs
  from the preceding predicted segment; repeated segment starts with an unchanged
  chord do not count. For each annotated chord change after the first segment, take
  the nearest candidate within `BOUNDARY_CAPTURE_WINDOW_S = 0.5` s and record the
  absolute difference in milliseconds; an unmatched change is a
  `BOUNDARY_MISS_PENALTY_MS = 500` ms miss. Median/p90 use NumPy's default linear
  interpolation and are in milliseconds. With no annotated changes at all, both are
  `0.0`, which means "no boundary evidence", not perfect timing.
- `evaluate()` accepts a single `.lab` file or a directory of `.lab` files; `tracks`
  counts the files scored. For per-track predictions, call `evaluate()` once per track.

## Targets (from the design spec; not yet confirmed)

- Duration-weighted accuracy ≥ 80%.
- Median boundary error < 100 ms on clean acoustic tracks.
- Messier mixes reported separately, never hidden.

## Exact command to run once matching audio is available

From the repository root, with the annotations installed by `bash scripts/setup.sh`
and a local directory of legally held, matching CD rips (FLAC/WAV; soundfile-readable)
at `AUDIO_DIR`:

```bash
AUDIO_DIR=/path/to/your/local/beatles/rips .venv/bin/python - <<'PY'
import os
from pathlib import Path
import numpy as np
from server import align, benchmark, recognizer
from server.benchmark import _boundary_errors_ms, _duration_accuracy, _read_lab

audio_dir = Path(os.environ["AUDIO_DIR"]).expanduser()
labels = benchmark.ensure_benchmark()
extensions = {".flac", ".wav", ".mp3", ".m4a", ".ogg"}
correct = total = 0.0
errors: list[float] = []
scored = 0

for lab in sorted(labels.rglob("*.lab")):
    audio = next(
        (p for p in audio_dir.glob(lab.stem + ".*") if p.suffix.lower() in extensions),
        None,
    )
    if audio is None:
        print(f"NO AUDIO for {lab.stem}; track skipped (not scored)")
        continue
    frames = recognizer.predict_chords(audio)
    beats = align.beat_grid(audio)
    segments = align.snap_segments(frames, beats)
    annotated = _read_lab(lab)
    track_correct, track_total = _duration_accuracy(segments, annotated)
    correct += track_correct
    total += track_total
    errors.extend(_boundary_errors_ms(segments, annotated))
    scored += 1

if not scored:
    raise SystemExit("No tracks scored — no matching audio; do not report numbers.")
print(f"dataset: {benchmark.DATASET_NAME}")
print(f"tracks: {scored}")
print(f"duration_weighted_accuracy: {correct / total if total else 0.0:.4f}")
print(f"median_boundary_error_ms: {float(np.median(errors)) if errors else 0.0:.1f}")
print(f"p90_boundary_error_ms: {float(np.percentile(errors, 90)) if errors else 0.0:.1f}")
PY
```

The command scores one prediction timeline per annotated track and aggregates as the
metric definitions require: total correct seconds over total annotated seconds, with
all boundary errors (including 500 ms misses) pooled before computing median/p90.
If a track has no matching audio it is listed and skipped, never fabricated. If no
tracks score at all, the command refuses to print numbers. Record the exact track
list, any skipped tracks, and any target not met in this file when the numbers exist.

If FLAC cannot be read by `soundfile`, first convert the rips to 22,050 Hz mono WAV
with `ffmpeg -i input.flac -ac 1 -ar 22050 output.wav` and point `AUDIO_DIR` there.
