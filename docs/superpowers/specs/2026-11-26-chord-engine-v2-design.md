# Chord engine v2 — design

Date: 2026-11-26
Status: awaiting approval. No implementation code has been changed.

## Intent and why

Zchord's chord recognition is inaccurate: it emits unnecessarily complicated chord qualities,
false changes and implausible progressions. The goal is a trustworthy MIR pipeline that a
beginner can use without being misled, while an advanced user can see genuine inversions,
borrowed chords and key changes. Accuracy must be demonstrated against human annotations,
not asserted.

Primary research evidence: `docs/research/2026-11-26-chord-engine-research.md` and
`docs/research/2026-11-26-benchmark-datasets-research.md`.
Current implementation audit: `server/recognizer.py`, `server/align.py`, `server/benchmark.py`,
`server/app.py`, `web/src/App.tsx`.

This migration also builds an independent benchmark and learning system: multi-format annotation
import, Harte normalization that preserves originals and annotator metadata, a broad metric suite,
error analysis, controlled tuning, legally safe training experiments, and an admin dashboard.

## Goals

- Replace the binary-template argmax with an NNLS-style chroma estimate and a key-aware HMM/Viterbi decoder, implemented in our own permissively licensed code on librosa primitives.
- Beat/bar-aware boundaries, minimum chord duration, and restricted chord vocabularies per display mode (beginner / intermediate / advanced).
- Key estimation with local key changes, borrowed-chord flags, and bass-aware inversion display in advanced mode.
- Honest confidence: a normalized score/margin, labelled as match strength until empirically calibrated; never invented percentages.
- Cache analyses by audio hash + engine version; keep all heavy processing on the backend.
- Benchmark old vs new on GuitarSet (CC BY 4.0): chord accuracy, change precision/recall, false-change count, key accuracy, timestamp error, and a beginner-usability check.
- Preserve the existing API, UI behaviour and tests while the new engine is behind a flag.
- Import JAMS, LAB, CSV and JSON annotations; normalize to Harte notation while retaining the original label, source file, annotator id, confidence and metadata.
- Support multiple human annotations per song and report disagreement instead of treating one annotation as truth.
- Evaluate root, quality, major/minor, inversion, weighted chord-symbol recall, transition precision/recall, false changes, timestamp error and key accuracy.
- Provide error analysis by category, controlled tuning of analysis parameters, and an admin dashboard for dataset/model comparison.
- Maintain separate train/validation/held-out test sets with explicit provenance and regression tests.

## Non-goals and anti-goals

- No GPL-licensed Chordino/Vamp code in the shipped app; no bundling of Omnizart checkpoints or Demucs weights.
- No LLM chord guessing, no LLM opinion as ground truth, and no fabricated confidence scores.
- No scraping Chordify's service or website; CASD is consulted only through its official GitHub repository.
- No copying Chordify's model outputs or treating one reference annotation as infallible.
- No automatic training on evaluation data; train/validation/test splits are recorded and enforced.
- No lyrics, stem export, microphone input or mobile app in this migration.
- Anti-goal: a "more accurate" engine that cannot be reproduced by the benchmark or that breaks the existing local-first flow.
- Anti-goal: presenting raw model scores as calibrated probabilities.

## Constraints

- Python 3.14, Node 26, ffmpeg, local-first, no server-side uploads to third parties.
- Permissive licenses for shipped code/models (MIT/Apache/BSD/ISC/CC-BY). librosa 1.0.1 is ISC and declares Python 3.14 support.
- Dataset licenses (verified from primary sources in the dataset research file):
  - **GuitarSet**: CC BY 4.0 annotations **and audio** — primary benchmark and only clearly usable audio+annotation training source.
  - **McGill Billboard**: CC0 annotations/features, but audio withheld due to copyright; usable as annotation-only benchmark when the user supplies matching audio; citation requested.
  - **ChoCo**: CC BY 4.0 except CASD/JAAH/Mozart subsets (CC BY-NC-SA 4.0); annotations/JAMS only, no audio.
  - **Chordify CASD**: CC BY-NC-SA 4.0 annotations and code, no audio; non-commercial and share-alike. Do not ship or use commercially; no Chordify scraping.
  - **Isophonics**: no license or commercial permission stated on the first-party site; treat as unresolved/blocked.
  - `jams` library is ISC but untested upstream on Python 3.14 (pure Python, universal wheel); `mir_eval` is MIT and CI-tested on 3.14.
- Existing API shapes (`AnalysisResult`, `ChordSegment`, routes, beat-grid UI) must keep working.

## Approaches considered

1. **Permissive in-house core (chosen).** Implement NNLS-style harmonic chroma, tuning compensation, bass chroma, key-aware HMM/Viterbi, beat/bar decoding and min-duration logic ourselves using librosa CQT/chroma/HPSS/beat APIs. Fully shippable, reproducible, no copyleft or unclear weights. Cost: more implementation work; accuracy must be earned on the benchmark.
2. **GPL Chordino as external engine.** Best-documented reference algorithm, but code is GPL-2.0-or-later and Linux/Python 3.14 needs a Vamp SDK source build. Rejected: incompatible with the permissive-only constraint.
3. **Omnizart / Demucs adapters.** Strong independent engine and source separation, but checkpoint licenses are undocumented/ science-only. Investigation only; not shipped. Could be revisited as opt-in user-supplied adapters in a later release.

## Design

### Pipeline (backend)

1. `ingest` produces mono 22,050 Hz WAV as today.
2. `features.py`: librosa CQT with tuning estimation; harmonic magnitude dictionary and NNLS activation (our implementation of the published NNLS-chroma idea); mid chroma, bass chroma, harmonic-change value; optional librosa HPSS prepass (flag, off by default).
3. `key.py`: local key estimation from chroma using a Krumhansl-style profile correlation over windows; key-change boundaries smoothed with a minimum region duration; borrowed-chord detection relative to the active key.
4. `decoder.py`: HMM/Viterbi over a restricted vocabulary. Transition prior: strong self-loop, small penalty for change, extra penalty for change off a beat/bar, key-relative prior that favours diatonic chords in the active key, no-chord state with conservative likelihood. Beam/vectorized NumPy implementation.
5. `segments.py`: convert decoded frames to segments; enforce minimum duration (documented first-party default 0.1 s, configurable); snap boundaries to beat/bar within a tolerance; merge sub-threshold runs into the preceding chord; keep genuine changes.
6. `confidence.py`: segment-level score from normalized emission margin and path stability. UI names it "match strength" until benchmark calibration; no percentage claim.
7. `engine.py`: protocol `analyze(wav) -> AnalysisResultV2` with implementations `legacy` and `nnls_v2`; feature flag `REA_CHORD_ENGINE`. Keep `AnalysisResult` fields and add optional fields with defaults so old JSON still parses.
8. `cache.py`: SHA-256 of WAV bytes + engine version + settings → cached analysis JSON under `data/cache/`; invalidate on settings changes.

### Vocabulary and display modes

- `beginner`: roots × {major, minor} + `N`; no sevenths, no slash chords.
- `intermediate`: adds 7, maj7, m7, sus2, sus4, dim, aug; no slash chords.
- `advanced`: full intermediate set + slash/bass variants (genuine inversions), add9, borrowed-chord and key-change flags.
- The decoder always works from a rich internal vocabulary, then maps to the display mode; a chord that cannot be represented in beginner mode is folded to its nearest supported symbol and marked as simplified, never silently invented.

### Benchmark, importer and learning subsystem

**Importer** (`server/importer.py`): readers for `.jams` (standard-library JSON parsing first; optional `jams` package only if needed and license-checked), `.lab`, `.csv` and `.json`. Each reader returns `AnnotationRecord(track_id, source_path, annotator_id, source_format, original_label, normalized_harte, segments, metadata)`. Original labels and annotator metadata are preserved verbatim; Harte normalization is additive, never destructive. Multiple records per track are kept and scored individually and as an agreement set.

**Dataset registry** (`server/datasets.py`): declares each dataset's license, commercial flag, audio availability, citation and source URL. Registry entries are data, not hard-coded branching. It refuses to load CASD/ChoCo NC-SA subsets for commercial or shipped workflows and marks Isophonics as unresolved. No Chordify service access.

**Metrics** (`server/metrics_v2.py`): root accuracy, chord-quality accuracy, major/minor accuracy, inversion accuracy (only where bass annotations exist), weighted chord-symbol recall (WCSR), transition precision/recall, false changes per minute, timestamp median/p90 error, key accuracy, plus the existing duration-weighted accuracy. Each metric declares the annotation requirements and reports `blocked` when ground truth is missing. Multiple annotations are scored per annotator and summarized with spread, not averaged into a false single truth.

**Error analysis** (`server/error_analysis.py`): buckets wrong roots, wrong qualities, false extensions, inversion errors, missed/false transitions, timing errors and key errors; emits per-song and aggregate counts with examples and links to the timeline view.

**Controlled tuning** (`server/tuning.py` + config): explicit, versioned knobs for NNLS sparsity, minimum duration, Viterbi self/transition priors, beat alignment tolerance, vocabulary and confidence thresholds. Every run records the knob set; no hidden auto-tuning on the test split.

**Training investigation**: only legally usable audio+annotation pairs are candidates (GuitarSet first). Annotation-only corpora (Billboard, ChoCo non-exempt subsets) may be used only if the user supplies matching legally held audio and records provenance. CASD/NC-SA data is not used for a commercial model. Train/validation/test splits are written to disk with file hashes; the test set is load-bearing and never used for tuning or training. No LLM judgment is used as a label.

**Admin dashboard** (backend endpoints + `/admin` React route): dataset size and license status, accuracy and error-rate summaries, genre breakdown where metadata permits, model-version comparison, and a song-level timeline comparison showing prediction vs each annotation. Built with the existing React stack and the project's impeccable UI flow; no auth in v1 (localhost only).

### Phases (each independently testable; no phase breaks the previous one)

0. **Seam and safety**: engine protocol, `legacy` golden tests, dataset license registry, expanded notices. No behaviour change.
1. **Core engine**: features, key, decoder, segmentation, confidence behind `REA_CHORD_ENGINE`; controlled tuning config.
2. **Display**: vocabulary modes, inversion/borrowed/key-change indicators, detected key vs Transpose; impeccable UI flow and component tests.
3. **Infrastructure**: audio-hash cache, optional HPSS prepass, regression suite pinned to legacy outputs where behaviour should be identical.
4. **Benchmark**: four-format importer, Harte normalization, multi-annotation support, full metric suite, error analysis, GuitarSet primary run, annotation-only corpora as blocked/conditional.
5. **Learning**: legally safe split files, parameter fitting/calibration on the GuitarSet **train** split only (profile weights, transition priors, confidence calibration), artifact = versioned knob set + fitted parameters; no neural model is trained in this phase, and a separate report investigates whether a learned model is worthwhile. Test split never trained on or tuned against.
6. **Admin**: `/admin` dashboard with dataset/accuracy/error/genre/version views and song-level timeline comparison.
7. **Decision point**: switch the default to v2 only after benchmark results, regression suite and explicit approval.

## Resolved decisions (controller calls)

1. **Display mode is a view-time mapping.** The decoder produces one rich analysis (full internal vocabulary, key regions, margins, basses). Beginner/intermediate/advanced are applied when rendering, so switching modes never re-runs audio. The frontend sends no mode on analysis; the mode is a UI setting. Cost: stored analyses must retain richer data than v1 (`extra="forbid"` models gain optional fields with defaults).
2. **This migration includes frontend work in phase 2.** Phases 0–1 are backend-only behind the flag; phase 2 adds the mode control, detected-key display, match-strength label, inversion/borrowed/key-change indicators and their tests, following the project's impeccable UI flow. The existing **Key** control is renamed **Transpose** (it changes pitch, not detected key); detected key is a separate read-only field, and capo remains a fret number.
3. **`REA_CHORD_ENGINE` is an environment variable read once at server import.** It affects new analyses only; stored `analysis.json` keeps its engine identity and is never silently re-analysed. Phase-0 golden tests force `legacy` by monkeypatching the engine factory. Cache keys include engine id and settings version, not display mode.
4. **GuitarSet is the primary runnable benchmark; other datasets are opt-in, annotation-only where audio is absent.** JAMS is JSON, so the first loader uses the standard library — no new runtime dependency. Headline accuracy is reported per display mode (intermediate as primary), with folding rules printed beside every table. GuitarSet's annotations are human-made by the dataset's contributors per its primary page; no model or LLM is treated as an annotator.
5. **Key accuracy uses global key ground truth only** (GuitarSet v1.1.0 key annotation; Billboard `tonic` header where audio is supplied). Key-change and borrowed-chord ground truth is not established by the datasets, so those metrics are explicitly **blocked**, not scored or guessed. Inversion accuracy is reported only where bass/slash annotations exist.
6. **Beginner usability is a deterministic DOM check**, not a human study: five fixed excerpts, viewport 1440×900, no scrolling, asserting that the current chord's bold label and active beat cell are visible and readable in beginner mode. The report states exactly what was checked.
7. **Bar grouping is an explicit 4-beat assumption**, configurable, with beat-only snapping as the truthful default and an off-beat transition penalty relative to the nearest beat. GuitarSet downbeats are used as a benchmark diagnostic only; production audio has no meter ground truth, and non-4/4 material is flagged in the report rather than silently mis-snapped.
8. **Dataset licenses gate use, not availability.** CASD and ChoCo's CASD/JAAH/Mozart subsets are CC BY-NC-SA 4.0: importable for local research only, never shipped or used in a commercial model. ChoCo's other subsets are CC BY 4.0 but annotation-only. Isophonics stays blocked until its terms are resolved. No Chordify website or service scraping under any circumstance.
9. **Original annotations are immutable.** Harte normalization adds a normalized field; the original label, annotator id, confidence and metadata survive in the record and are displayed in the admin comparison. Multiple annotations are not collapsed into a single truth.
10. **Splits are files, not hints.** `data/splits/{train,validation,test}.json` list track ids and file hashes, are committed as metadata, and the benchmark refuses to train or tune on the test split. Every tuning run records its knob set and dataset split.
11. **Admin dashboard is localhost-only and read-only in v1.** It exposes dataset/license status, metrics, errors, genre where available, model-version comparison and song timelines; it does not trigger training or change data.
12. **"Training" in this migration means parameter fitting, not a neural model.** The train split is used to fit profile weights, transition priors and confidence calibration for the hand-built engine. A model version is the hash of the knob set plus fitted parameters. Any neural training is a research question in a separate report, not a Phase-5 deliverable. Cost: less ambitious learning, but nothing unverifiable ships.
13. **Isophonics stays as legacy-only regression.** `scripts/setup.sh` and `tests/test_benchmark.py` keep working unchanged; the dataset is license-gated, never a headline comparison, and marked unresolved in every public table. Cost: we keep a blocked benchmark, but do not break existing behaviour or claim rights we lack.
14. **Multi-annotation headline is a distribution, not a single truth.** Each annotator is scored separately; tables show per-annotator values plus median and minimum spread. Phase-7 gate requires the new engine to improve the median without regressing any annotator beyond an agreed tolerance. Cost: no simple one-number headline, but no false consensus.
15. **Folding applies symmetrically to predictions and ground truth.** For a display-mode table, both sides are folded with the same nearest-supported-symbol rule used by rendering; a separate raw, rich-vocabulary table is reported alongside it. Cost: folded numbers measure display-level usefulness, not pure MIR accuracy; the raw table prevents that from being hidden.

## What's left to the builder

- Exact NNLS solver implementation details and numeric thresholds, tuned on GuitarSet.
- Exact GuitarSet subset size and download size after inspection.
- Whether the advanced slash-chord display needs a schema change to `ChordSegment` (likely an optional `bass` field, backward compatible).
- Exact JAMS field mapping per dataset subset and the set of genres with enough tracks for a meaningful breakdown.
- Whether optional `jams`/`mir_eval` packages are needed at all (standard-library JSON plus our own metrics may suffice; both are permissively licensed).
- Exact GuitarSet train/validation/test split after inspecting track metadata.
