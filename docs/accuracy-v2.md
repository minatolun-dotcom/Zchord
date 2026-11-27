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

## BTC promotion gate

GuitarSet is the **only corpus** behind any accuracy claim here; no
Chordify site content is used and no unpaired annotations are scored.
BTC stays **opt-in** via `REA_CHORD_ENGINE=btc` unless this gate passes:
`raw_vocabulary_accuracy >= legacy + 0.02` and
`transition_recall >= legacy - 0.01`, both on GuitarSet.
Gate result: **NOT PROMOTED**.
BTC is compared only when `ZCHORD_BTC_CHECKPOINT` (or the default
checkpoint path) points to an existing file; without one it is excluded
and the legacy/v2 pair is unchanged. No default engine is changed here.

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

> **Phase-7 decision:** the durable, hand-maintained record is in
> [`accuracy-v2-decision.md`](accuracy-v2-decision.md); no default engine
> changes without explicit approval after an actual evaluation.
