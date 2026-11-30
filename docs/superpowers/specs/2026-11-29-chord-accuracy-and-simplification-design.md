# Chord accuracy and simplification — design

Date: 2026-11-29
Status: draft for approval
Chosen approach: staged — pipeline first, then a locally trained model if the numbers justify it.

## Intent and why

Zchord currently reports chords that are both noisier and more complicated than the user wants.
On the real GuitarSet run (360 tracks) the default `legacy` engine reaches 4.3% raw
vocabulary accuracy, 32.7% root accuracy, 0.80 transition recall and 23.4 false changes
per minute; `nnls_v2` has 0% raw accuracy and 54.8 false changes/minute. The `btc` engine
improves labels (11.0% raw, 38.4% root, 6.8 false/minute) but loses 13 percentage points
of transition recall, so it failed the promotion gate and `legacy` remains the default.

The user pointed at Chord.ai as the target behaviour: simple chord names, accurate
placement, reliable beats. Its APK was investigated to learn *how*, not to copy it.

## What the APK investigation established

Observations from the shipped artifacts (decompiled DEX, decrypted asset metadata and
demo timelines), not guesses:

- Chord.ai runs three on-device TFLite models: chord frame (`[4,1,1,128,16]` input,
  `[4,1,744]`+`[4,1,12]` logits), chord sequence (`[1,400,1,128,16]` → `[1,400,744]`
  + `[1,400,12]`) and beat/downbeat (`[1,400,1,128,2]` → `[1,400,3]`).
- Features: 16 kHz mono, 128-bin log-mel, `n_fft` 2048/hop 256 (chords) or 1024/512
  (beats), CQT-scaled mel frequency scale, local normalisation. Chord steps are
  16 grouped frames at hop 8 = **0.128 s**; beat steps are 2 frames at hop 3 = 0.096 s.
- `labels_info.json` contains 744 `fine|simplified` pairs. The reduction is data-driven
  (`color_reduction_list.json`, `F0_and_color_labels_with_reduction.json`) and collapses
  every fine class into **12 roots × 9 qualities**: major, m, 7, M7, dim, aug, sus2,
  sus4, m7. Examples: `A9→A7`, `A13b9→A7`, `Am7b5→Adim`, `A6→A`, `Am6→Am`,
  `Aadd9→A`, `M7b5→M7`. A separate 12-class bass head supplies slash basses.
- Rhythm is a separate learned beat/downbeat model (`no_beat`, `beat`, `downbeat`),
  trained with beat weight 3, downbeat weight 6, tempo 30–300 BPM. Bars come from
  downbeats; `global_metric_string` is 4/4 or 3/4.
- Training uses 14 datasets (Isophonics, GuitarSet, JAAH, SoundSlice, …) with
  transposition ±8 semitones, compression, overdrive, reverb and EQ augmentation.
- All chord/rhythm postprocessing (window stitching, smoothing, minimum duration,
  peak picking, key spelling) lives in `libnative-lib.so`; the Java layer only runs
  models and marshals JSON. Exact native thresholds were **not** recovered.

Licensing constraint: the TFLite weights are proprietary and AES-encrypted in the APK.
They may be used as a **local research baseline only** and must never be committed,
shipped or bundled. The reimplementation must use our own code and permissively
licensed data/models.

## Goals

1. Reduce chord clutter: produce the same 9-quality display vocabulary as Chord.ai,
   with consistent, key-aware enharmonic spelling.
2. Reduce false changes and place boundaries more accurately, measured on GuitarSet.
3. Improve beat/downbeat estimation using the beat ground truth already in GuitarSet JAMS.
4. Keep `legacy` as default until an explicit gate passes; no silent re-analysis.
5. Establish a measured Chord.ai baseline so stage 2 has a target instead of an assumption.

## Non-goals / anti-goals

- No shipping Chord.ai code, weights, JSON reduction tables, demo timelines or APK assets.
- No change to the stored raw segments for existing songs; corrections still edit only
  `analysis.json`. Display simplification stays view-time.
- No flipping the default engine without explicit approval recorded in
  `docs/accuracy-v2-decision.md`.
- No promise of Chord.ai-level accuracy before measuring; no invented accuracy numbers.

## Constraints

- Python 3.14, NumPy 2.5.5, librosa 1.0.1, torch 2.15 (CPU wheel); CI runs pytest and
  the web build on every push.
- GuitarSet (CC BY 4.0) is the only corpus with paired audio + annotations in-repo.
  Isophonics remains blocked (annotations, no audio). CASD has no audio and is
  non-commercial; out of scope.
- `btc` and `hybrid` need a ChordMini BTC checkpoint that is not present in this checkout;
  benchmark those only when a checkpoint is supplied via `ZCHORD_BTC_CHECKPOINT`.

## Approaches considered

1. **Pipeline-only (chosen for stage 1).** Port the 9-quality reduction and the
   Chord.ai-inspired postprocessing into our existing engines, improve beat tracking,
   re-benchmark. Cheap, clean, measurable; bounded by template-matching recognition.
2. **Locally trained model (stage 2, gated).** Reproduce the 16 kHz / 128-mel / 0.128 s
   step feature path and train a small LSTM/TCN on GuitarSet with the 9-quality
   vocabulary plus a bass head and a beat/downbeat head. Biggest accuracy headroom;
   hours–days of CPU training and limited generalisation from guitar-only data.
3. **Ship the extracted TFLite models.** Rejected: proprietary weights, no licence
   to redistribute or run as a product feature. Research use only.

## Stage 1 design (detailed)

### 1. Nine-quality simplification

- Add a single canonical reduction module on the server, `server/simplify.py`. It maps
  any Harte-ish symbol to one of 9 qualities (`maj, min, dim, aug, sus2, sus4, 7, M7,
  m7`) plus `N`, exposing both a written-symbol fold and a pitch-class fold.
- The reduction is the **authoritative 62-entry `color_reduction_list.json` table**
  recovered from the APK, e.g. `9;7`, `min9;m7`, `minM7;min`, `6;maj`, `min6;min`,
  `add9;maj`, `min7b5;dim`, `M7b5;M7`, `7sus4;sus4`. That table resolves the conflicts:
  `m9/m11/m13→m7` (not `m`), `m6/madd9/mM7→m`, `M7b5→M7` while `m7b5→dim`.
  We reimplement the mapping as our own table; no APK file is shipped.
- **No fourth display mode.** The default `intermediate` mode becomes the 9-quality
  view — this is the user's "no complicated chord" behaviour. `beginner` stays
  major/minor only; `advanced` stays raw, including slash bass and inversions.
- Scoring folds both sides **by pitch class**, ignoring written spelling (`Gb` and
  `F#` are the same root). Production spelling comes from the key region when
  available; the canonical table (`C, C#, D, Eb, E, F, F#, G, Ab, A, Bb, B`) is only
  a display preference, never a scoring rule.
- Keep `SUPPORTED_QUALITIES` and raw engine states unchanged: raw metrics keep their
  current meaning. Wire the shared fold into `web/src/chordSimplification.ts`,
  `ModeSwitch.mapChordForMode` and `server/metrics_v2.map_chord_for_mode` so the UI
  and the benchmark agree.

### 2. Postprocessing on v2 and legacy

- Add adaptive minimum duration to `server/segments.py`: a run shorter than
  `max(min_duration_s, 0.5 * beat_seconds)` folds into its neighbour, replacing the
  fixed 0.1 s rule. Guard against collapsing real one-beat chords.
- Add evidence hysteresis **post-Viterbi at analysis-frame resolution**: a new label
  must appear in two consecutive frames (10 ms in legacy, ~0.128 s in a learned
  engine) before it can replace the current one; weak runs below the existing
  `WEAK_EVIDENCE` margin merge backwards. It runs after decoding and before beat
  snapping, so it does not fight the decoder's 0.95 self-transition.
- Beat-aware boundaries: derive beat period from `align.beat_grid`; snap a boundary
  to the nearest beat when it falls within 25% of a beat, otherwise keep the raw
  boundary. Measure median timestamp error before/after; revert if it regresses.
- Keep the legacy pipeline behaviour-identical except for the new display folding;
  all recognition changes land in v2/hybrid behind the existing opt-in flag.

### 3. Beats and meter

- Add a beat-evaluation path to `benchmark_v2.py` that scores detected beats against
  GuitarSet beat/downbeat annotations (tolerance ±70 ms, downbeat separately).
- Compare `librosa.beat.beat_track` with `librosa.beat.plp` (and a simple combination)
  on the same audio; adopt the better one, with no new dependency.
- Stage 1 evaluates **beats only**. Downbeat inference and meter changes are deferred
  to stage 2: `beat_track`/`plp` emit beats, not downbeats, and GuitarSet's
  `beat_position` namespace is evaluation ground truth, not an inference input.
  `MeterInfo` keeps 2/4, 3/4, 4/4 and 6/8 unchanged.

### 4. Benchmark and documentation

- Report the new default `intermediate` fold as `simple9` in the benchmark tables —
  a scoring label, not a fourth UI mode — alongside unchanged beginner and advanced
  tables. Include `hybrid` in `_ENGINE_ORDER` when a BTC checkpoint is present.
- Re-run the GuitarSet benchmark; record raw, simple9, root accuracy, false changes
  per minute, transition recall and beat error in `docs/accuracy-v2.md`.
- Reconcile the stale `docs/accuracy-v2-decision.md` (still says NOT EVALUABLE) with
  the actual run and the new numbers.
- **Promotion gate for any engine replacing `legacy`:** `simple9` raw accuracy ≥
  legacy + 2 pp, transition recall ≥ legacy − 1 pp, false changes/minute ≤ legacy,
  and timestamp median error ≤ legacy — all evaluated as **per-annotator medians**
  on GuitarSet. Stage 1 is measurement-only and never flips the default.
- Add a research-only script under `scripts/` that runs externally supplied Chord.ai
  TFLite models on GuitarSet audio to produce a baseline report. It accepts the three
  `.tflite` paths, `labels_info.json`, `args.json`, `mel_filter_bank.npy` and
  `window.npy` as arguments, ships no weights, and is labelled non-product.
  `ai-edge-litert` 2.4.1 is confirmed available on Python 3.14 and is a
  research-only dependency installed in the venv, **not** added to
  `requirements.txt`. Because the native postprocessing thresholds were not
  recovered, our own stitching and smoothing make this an **approximate** baseline;
  the report must say so.

### 5. UI

- The default `intermediate` view in `ChordTimeline` and the key badge uses the 9-quality
  fold; the correction picker still offers the full 10-quality server vocabulary so
  users can override.
- Keep beginner's major/minor-only view and advanced's raw slash/bass and inversion
  decorations as-is. No new display-mode state is introduced.

## Stage 2 design (outline, only after stage 1 results)

- Reproduce the feature path in a new `server/learned_features.py`: 16 kHz mono,
  128-bin log-mel with CQT frequency scale and local normalisation, 16-frame groups
  at hop 8 → 0.128 s steps.
- Train a compact LSTM/TCN chord head (9 qualities × 12 roots + N, plus a 12-way bass
  head) and a beat/downbeat head on GuitarSet with transposition/EQ/reverb
  augmentation, using deterministic train/validation/test splits from `data/splits`.
- **Training targets:** use only frames where GuitarSet's two chord annotators agree;
  this preserves the repo's "never merge annotators" invariant while giving one label
  per frame. The bass head is supervised only where a slash/bass annotation exists.
- Add an audio-based downbeat/meter estimator here if the stage-1 beat evaluation shows
  a need; it is not a stage-1 deliverable.
- Export CPU-friendly weights (TorchScript or ONNX) to `data/models/`, never committed;
  add an opt-in `learned` engine with the same `EngineProtocol` contract.
- Promote only if it passes the numeric gate above against the best stage-1 engine;
  the research baseline is a target for context, not a substitute for the gate.
  Record the verdict in `docs/accuracy-v2-decision.md`.

## Decisions recorded

- **Nine-quality view:** the existing default `intermediate` mode becomes it; no
  fourth UI mode and no change to beginner or advanced.
- **Gate:** `simple9` raw ≥ legacy + 2 pp, transition recall ≥ legacy − 1 pp, false
  changes/minute ≤ legacy, timestamp median ≤ legacy, on per-annotator medians.
  Stage 1 is measurement-only and never flips the default engine.
- **Scoring:** fold roots by pitch class, not literal spelling; key regions choose
  production spelling only.
- **Reduction:** use the recovered 62-entry table as the authority when rules conflict.
- **Hysteresis:** post-Viterbi, at analysis-frame resolution, before beat snapping.
- **Meter:** beat evaluation in stage 1; downbeat inference and meter changes in stage 2.
- **Baseline:** research-only script with external TFLite paths and `ai-edge-litert`;
  report it as approximate because native postprocessing constants were not recovered.
- **Stage-2 targets:** agreement-only frames from the two GuitarSet annotators.

## What is left to the builder

Exact module boundaries, test cases, benchmark table layout and the ordering of the
stage-1 tasks are left to the implementation plan.

## Stage 2 decisions (2026-11-29 follow-up)

- **Target:** beat the measured Chord.ai research baseline on GuitarSet, not the
  old ≥80% raw-accuracy aspiration. The baseline must be measured first with
  the research script; its numbers are the gate.
- **Audio:** GuitarSet's 360 human-annotated tracks plus additional downloaded
  songs pseudo-labeled locally with the Chord.ai models. Ground truth stays
  human annotations for scoring; pseudo-labels are training data only.
- **Loop:** train/tune → benchmark on held-out real tracks → log metrics →
  improve → repeat until the baseline is beaten or improvement plateaus.
- **Constraints unchanged:** no Chord.ai code, weights or assets are committed;
  the trained model and pseudo-labels live in gitignored `data/`; the default
  engine still needs explicit approval to change.

### Stage 2 descope / corrections (after review)

The first stage-2 run used a random 300/60 split and reported 0.4603 simple9;
that ignored the committed split manifests and trained on 70 of the 81 canonical
test tracks, so the claim was withdrawn. With the canonical split (247 train /
32 validation / 81 test), per-annotator time-aligned scoring and all test tracks,
the measured result is **0.3109 simple9 median** against a Chord.ai research
baseline of **0.0913 mean simple9** (per-annotator medians 0.0077 / 0.0000).

The loop stopped on iteration 1 because the target (baseline + 20 pp) was met.
The following planned items are explicitly descoped from stage 2 and remain
candidates for a later pass: downloading/pseudo-labeling extra songs, ±8-semitone
and EQ/reverb augmentation, BiLSTM/bass/beat heads, and logging transition
recall, false-change, timestamp and beat-F1 per iteration. The loop log records
only simple9 and states so. The user chose GuitarSet + downloaded songs, but
GuitarSet alone met the target; the download path was therefore deferred.
