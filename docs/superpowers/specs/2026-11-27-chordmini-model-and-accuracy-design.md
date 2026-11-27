# ChordMini-inspired accuracy, key and meter — design

Date: 2026-11-27
Status: draft for approval (decisions 2026-11-27: BTC-SL checkpoint, GuitarSet-only evaluation, 2 pp promotion gate)

## Intent and why

Three user-visible problems remain in Zchord: the detected-key badge is blank,
chord changes are judged unreliable, and the timeline has no bar or time-signature
markers. ChordMini (`ptnghia-j/ChordMiniApp`, `ptnghia-j/ChordMini`, both MIT)
publishes a working local-first recognition pipeline and a dense, beat-accurate
UI. The user chose **option 2**: adopt the pretrained weights, and evaluate
accuracy against songs associated with Chordify.

## Goals

- Make the detected key populated from the recording, independent of transposition.
- Improve chord-change accuracy using ChordMini's pretrained BTC checkpoint and
  inference pipeline, measured against ground truth rather than assumed.
- Mark bar boundaries and show a time signature when there is enough evidence.
- Evaluate legacy vs BTC on the same audio with legally usable annotations.
- Adapt the most useful ChordMini UI patterns into Zchord's existing plain-CSS
  React app (bar/meter badge, Roman numerals, section colours, capo preview).

## Non-goals

- No scraping of chordify.net. Its terms prohibit automated collection, free
  visitors may play only a few songs, and there is no documented public API.
- No shipping Chordify audio or Chordify annotations as product data.
- No wholesale copying of ChordMini's Tailwind/Framer components; port ideas
  and algorithms into our own components and stylesheet.
- No chatbot, lyrics transcription, MIDI/PDF export, mini-games, or paid BYOK
  integrations in this change.
- No silent re-analysis of stored songs; raw segments stay immutable.

## Constraints and facts established during investigation

- ChordMini weights in the local clone: BTC `btc_model_large_voca.pt` (~12 MB),
  BTC PL `btc_model_best.pth` (~35 MB), `2e1d_model_best.pth` (~27 MB).
- ChordMini inference: 22.05 kHz mono, log-CQT 144 bins / 24 bins per octave /
  hop 2048 from C1, 108-frame overlapping windows with vote averaging,
  Gaussian smoothing (k=9) and majority filtering, 170-class Harte vocabulary.
- Beat tracking: madmom `RNNBeatProcessor` + `DBNBeatTrackingProcessor`, or
  librosa. Meter: chord-change alignment to downbeat candidates (3 vs 4).
- Our venv is Python 3.14, numpy 2.5.5, librosa 1.0.1; torch 2.15 has a cp314
  wheel (~539 MB), so installation is feasible. madmom compatibility with
  numpy 2.x is unverified and must be checked before depending on it.
- `server/engine.py` already has an engine seam with `legacy` and `nnls_v2`;
  stored analyses record `engine`/`engine_version`.
- `server/key.py` already estimates key regions but `LegacyEngine` never calls
  it, which is why the badge is blank.
- CASD (the Chordify Annotator Subjectivity Dataset) is CC BY-NC-SA 4.0,
  50 Billboard songs with four expert annotations each, JAMS only, **no audio**.
  `server/datasets.py` already records this license and blocks commercial use.
- GuitarSet is CC BY 4.0 with paired audio and annotations and is already the
  primary corpus for `server/benchmark_v2.py`.

## Approaches considered

1. **Pipeline-only.** Adopt smoothing, snapping and meter scoring without new
   weights. Cheap, but bounded by our current recognizer and unlikely to close
   a real accuracy gap.
2. **Weights as the engine (chosen).** Add a `btc` engine that runs the MIT
   BTC-SL checkpoint and the `ChordMiniModel` reference inference path locally,
   behind an opt-in flag, with `legacy` unchanged as the default until the
   promotion gate below passes. This is the option the user selected.
3. **Replace the engine outright.** Make BTC the default immediately. Rejected:
   it changes every new analysis before we have evidence and loses the safety
   of the existing engine identity/flag.

## Design (chosen approach)

### Engine

- New `server/btc_engine.py` implementing `EngineProtocol`, wiring a vendored,
  attributed copy of the relevant MIT inference helpers from `ChordMiniModel`
  (CQT features, 108-frame window voting, Gaussian smoothing, majority filter,
  170-class label mapping) to the **BTC-SL** checkpoint
  `btc_model_large_voca.pt` (~12 MB), the checkpoint pinned by
  `ChordMiniModel/config/ChordMini.yaml`. BTC-PL and 2E1D stay out of scope.
- Checkpoint path comes from `ZCHORD_BTC_CHECKPOINT`, default
  `data/models/btc_model_large_voca.pt`; it is never committed. Analysis
  records `engine="btc"` and a version. Missing checkpoint is a clear error,
  never a silent fallback.
- `REA_CHORD_ENGINE=btc` selects it in `server/engine.py`; `legacy` remains the
  default. Corrections still edit only the per-song `analysis.json`.

### Key and meter

- Run `estimate_key_regions` for every engine and persist `key`/`key_regions`,
  so the badge is populated without LLM access. Keep transposition separate.
- Add a `meter` field (2/4, 3/4, 4/4, 6/8 with confidence) and bar boundaries
  to the analysis result, inferred from beat/downbeat candidates plus chord
  changes. When confidence is low, store `null` and show no marker.
- Existing songs are not rewritten; newly analysed songs gain the fields.

### UI

- Header shows the detected key and, when confident, `4/4` or `3/4` beside BPM.
- Timeline marks bar starts with a subtle tint and an optional bar number;
  no vertical playhead line is reintroduced.
- Add a Roman-numeral toggle and colour-coded section legend only if meter and
  key evidence are present.

### Evaluation

- `btc` vs `legacy` run on identical audio; metrics use the existing
  `benchmark_v2` comparison harness with GuitarSet as the licensed corpus.
  Accuracy claims are scoped to GuitarSet; no Chordify-site content is used.
- CASD is out of scope for this change: its annotations have no paired audio
  and no such audio was supplied. It may be revisited as a local-only path if
  the user later provides legally obtained recordings; nothing from Chordify
  is committed. The license registry continues to block CASD commercially.
- **Promotion gate:** BTC replaces `legacy` as the default only when its
  `raw_vocabulary_accuracy` on GuitarSet is at least 2 percentage points above
  legacy's, with `transition_recall` no more than 1 percentage point below
  legacy's. Otherwise BTC remains opt-in indefinitely via `REA_CHORD_ENGINE=btc`.
- Publish raw accuracy and per-mode tables; if a corpus is absent, report
  `blocked`, never zero.

## Build order (left to the implementer)

1. Verify/install torch and madmom compatibility; pin requirements.
2. Vendor inference helpers with MIT attribution; add unit tests for feature
   shape, label mapping and smoothing.
3. Add the `btc` engine factory behind the flag; keep all existing tests green.
4. Add key and meter to all engines; extend schemas and UI.
5. Wire the benchmark comparison and run it; record results in docs.
6. Add the small UI adaptations; verify with tests and rendered pages.

## Decisions recorded

- Checkpoint: BTC-SL `btc_model_large_voca.pt`, selected with
  `ZCHORD_BTC_CHECKPOINT`.
- Evaluation corpus: GuitarSet only for now; no Chordify content is collected
  or committed. CASD may be revisited with locally supplied audio.
- Default engine: `legacy` stays default unless BTC passes the promotion gate
  above; otherwise BTC is opt-in only.
- Agent's calls (not user decisions): module boundaries, exact dependency pins,
  meter algorithm details, and UI styling are left to the plan.
