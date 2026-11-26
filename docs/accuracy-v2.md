# Accuracy v2 — legacy vs nnls_v2

Status: **BLOCKED**

Primary dataset: **GuitarSet CC BY 4.0**, https://zenodo.org/records/3371780.
Citation: Xi, Bittner, Pauwels, Ye & Bello, 'GuitarSet: A Dataset for Guitar Transcription', ISMIR 2018 (Zenodo record 3371780, v1.1.0).
Audio and annotations are downloaded from Zenodo and verified with the
SHA-256 pins in `server/benchmark_v2.py`; Isophonics stays legacy-only,
license-unresolved and is never a headline comparison here.

## Folding and reporting rules

- Display-mode tables fold **both** predictions and ground truth with the
  same nearest-supported-symbol rule used by the UI.
- The **raw rich-vocabulary** accuracy is published in every table beside
  the folded numbers, so folding can never hide a mismatch.
- Each human annotation is scored separately; the headline is the median
  of per-annotator values with the minimum shown beside it, never one
  collapsed truth.
- A metric whose ground truth is absent is marked `BLOCKED`, not zero.

## Mode: beginner

### legacy — blocked (0 tracks)

| metric | median | min | per-annotator | status |
|---|---|---|---|---|
| root_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| quality_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| major_minor_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| inversion_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| wcsr | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| transition_precision | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| transition_recall | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| false_changes_per_minute | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| timestamp_median_ms | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| timestamp_p90_ms | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| key_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| raw_vocabulary_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |

Per-annotator ids: —

Error buckets: wrong_root=0, wrong_quality=0, false_extension=0, inversion=0, missed_transition=0, false_transition=0, timing=0, key=0

### nnls_v2 — blocked (0 tracks)

| metric | median | min | per-annotator | status |
|---|---|---|---|---|
| root_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| quality_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| major_minor_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| inversion_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| wcsr | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| transition_precision | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| transition_recall | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| false_changes_per_minute | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| timestamp_median_ms | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| timestamp_p90_ms | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| key_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| raw_vocabulary_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |

Per-annotator ids: —

Error buckets: wrong_root=0, wrong_quality=0, false_extension=0, inversion=0, missed_transition=0, false_transition=0, timing=0, key=0


## Mode: intermediate

### legacy — blocked (0 tracks)

| metric | median | min | per-annotator | status |
|---|---|---|---|---|
| root_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| quality_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| major_minor_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| inversion_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| wcsr | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| transition_precision | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| transition_recall | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| false_changes_per_minute | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| timestamp_median_ms | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| timestamp_p90_ms | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| key_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| raw_vocabulary_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |

Per-annotator ids: —

Error buckets: wrong_root=0, wrong_quality=0, false_extension=0, inversion=0, missed_transition=0, false_transition=0, timing=0, key=0

### nnls_v2 — blocked (0 tracks)

| metric | median | min | per-annotator | status |
|---|---|---|---|---|
| root_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| quality_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| major_minor_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| inversion_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| wcsr | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| transition_precision | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| transition_recall | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| false_changes_per_minute | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| timestamp_median_ms | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| timestamp_p90_ms | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| key_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| raw_vocabulary_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |

Per-annotator ids: —

Error buckets: wrong_root=0, wrong_quality=0, false_extension=0, inversion=0, missed_transition=0, false_transition=0, timing=0, key=0


## Mode: advanced

### legacy — blocked (0 tracks)

| metric | median | min | per-annotator | status |
|---|---|---|---|---|
| root_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| quality_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| major_minor_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| inversion_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| wcsr | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| transition_precision | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| transition_recall | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| false_changes_per_minute | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| timestamp_median_ms | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| timestamp_p90_ms | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| key_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| raw_vocabulary_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |

Per-annotator ids: —

Error buckets: wrong_root=0, wrong_quality=0, false_extension=0, inversion=0, missed_transition=0, false_transition=0, timing=0, key=0

### nnls_v2 — blocked (0 tracks)

| metric | median | min | per-annotator | status |
|---|---|---|---|---|
| root_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| quality_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| major_minor_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| inversion_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| wcsr | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| transition_precision | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| transition_recall | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| false_changes_per_minute | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| timestamp_median_ms | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| timestamp_p90_ms | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| key_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |
| raw_vocabulary_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no paired audio and annotation tracks available) |

Per-annotator ids: —

Error buckets: wrong_root=0, wrong_quality=0, false_extension=0, inversion=0, missed_transition=0, false_transition=0, timing=0, key=0


> **No accuracy numbers were fabricated.** No paired, verified
> GuitarSet audio and annotations were available for this run, so
> every metric above is blocked. Run `python -m server.benchmark_v2`
> with `REA_GUITARSET_DOWNLOAD=1` and network access to populate it.
> On a checksum mismatch the archive is kept for inspection; recompute
> with `sha256sum` and, for the audio zip, set
> `REA_GUITARSET_AUDIO_SHA256` to a locally verified digest.

## Phase-7 decision (2026-11-27, manual sign-off)

**Gate:** v2 may become the default only if it improves the per-annotator
**median** on GuitarSet without regressing any annotator beyond the agreed
tolerance (spec resolved decision 14). The median and spread come from
per-annotator values, never from one collapsed "truth".

**Outcome: NOT EVALUABLE — the gate was neither passed nor failed.**
No paired, checksum-verified GuitarSet audio and annotations exist in this
checkout; every table above is `BLOCKED` (0 tracks). With no per-annotator
values there is no median to compare, no baseline to improve on and no
annotator delta to test against the tolerance. The synthetic fixture tests
verify that the metric code runs; they are not accuracy measurements and were
not used to infer a verdict.

**Default engine: `legacy`.** `nnls_v2` is implemented and registered in the
production factory (`server/engine.py`); `REA_CHORD_ENGINE=nnls_v2` selects it
for new analyses and is covered by a factory test. This opt-in neither changes
the default nor implies approval to change it.

**Approval:** switching the default to `nnls_v2` requires a separate, explicit
decision after the gate has actually been evaluated. Passing the gate later
would not by itself flip the default.

**Also blocked / not scored:** global key accuracy needs GuitarSet key ground
truth; chord-change and borrowed-key ground truth is not established by these
datasets, so those metrics remain `BLOCKED`; inversion is scored only where
bass/slash annotations exist. The five-excerpt, 1440×900, no-scroll DOM
usability check was not run here (no dataset). The component test
`web/src/components/ChordTimeline.test.tsx` verifies bold chord labels, a
minimum block width, the active beat cell and playhead placement, but is not a
substitute for that check.

**To unblock:** run `REA_GUITARSET_DOWNLOAD=1 python -m server.benchmark_v2`
with network access, verify both SHA-256 pins, regenerate the tables above,
then evaluate the median/no-regression gate and record explicit approval
separately before changing the default engine.
