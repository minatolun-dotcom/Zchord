# BTC Engine, Key, Meter and Licensed Accuracy Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an opt-in BTC model engine with populated key and meter evidence, bar markings, and a licensed GuitarSet A/B benchmark with a defined promotion gate.

**Architecture:** Port the MIT ChordMini reference inference helpers into a small `server/btc_inference.py`, wrap them in `BTCEngine` behind the existing engine seam, and keep `legacy` the default. A new `server/meter.py` infers time signature and bar times; key regions come from our existing `server/key.py`. The UI reads the same persisted analysis, so view modes and corrections stay consistent.

**Tech Stack:** Python 3.14, numpy 2.5.5, librosa 1.0.1, PyTorch CPU 2.15, BTC-SL checkpoint `btc_model_large_voca.pt`, pytest; React/TypeScript + Vitest for the UI.

**Spec:** `docs/superpowers/specs/2026-11-27-chordmini-model-and-accuracy-design.md`

## Global Constraints

- MIT source is `ptnghia-j/ChordMiniModel` and `ptnghia-j/ChordMiniApp`; attribution required. No Chordify site scraping; no Chordify content committed.
- Checkpoint path comes from `ZCHORD_BTC_CHECKPOINT`, default `data/models/btc_model_large_voca.pt`; never commit weights.
- `legacy` stays the default unless the promotion gate passes: `raw_vocabulary_accuracy >= legacy + 0.02` and `transition_recall >= legacy - 0.01` on GuitarSet.
- Feature facts pinned: sample rate 22050, CQT 144 bins, 24 bins/octave, hop 2048, fmin C1, window 108 frames, majority kernel 9, 170-class vocabulary, normalization mean/std from the checkpoint.
- Stored analyses with older JSON must still validate; raw segments are never rewritten.

## Review Focus

- Missing checkpoint: `BTCEngine.analyze()` must raise a clear error, never silently return legacy output — Task 2 test `test_btc_engine_requires_checkpoint`.
- No torch or wrong Python: importing `server.btc_engine` without torch must not break the default engine — Task 2 test `test_engine_factory_is_lazy`.
- No key evidence: the badge stays `—` and no key is invented — Task 3 test `test_legacy_engine_leaves_key_null_without_evidence`.
- Low-confidence meter: `meter` is `null` and no bar markers are drawn — Task 3 test `test_estimate_meter_needs_evidence`; Task 4 test `test_timeline_draws_no_bar_markers_without_meter`.
- Empty or corrupt audio: BTC returns an empty result without crashing — Task 2 test `test_btc_engine_handles_empty_features`.

---

### Task 1: Dependencies, vendored inference helpers, attribution

**Files:**
- Modify: `requirements.txt` (add `torch==2.15.0` CPU wheel pin; pin `madmom==0.16.1` only if verified against numpy 2.5)
- Create: `THIRD_PARTY_NOTICES.md`
- Create: `server/btc_inference.py`
- Test: `tests/test_btc_inference.py`

**Interfaces:**
- Produces: `compute_btc_features(wav_path: Path) -> tuple[np.ndarray, float]` (log-CQT frame matrix and exact frame duration `2048/22050`), `predict_sliding_windows(model, features: np.ndarray, mean: np.ndarray, std: np.ndarray, seq_len: int = 108, kernel_size: int = 9) -> np.ndarray` (per-frame class indices), `idx_to_symbol(index: int) -> str`, `majority_filter(indices: np.ndarray, kernel_size: int) -> np.ndarray`, `load_btc_model(path: Path) -> tuple[object, np.ndarray, np.ndarray]`.

- [ ] **Step 1: Verify the runtime and install dependencies**

Run: `.venv/bin/python -c "import torch; print(torch.__version__)"`, then `.venv/bin/python -m pip install torch==2.15.0` if missing. Probe madmom with `.venv/bin/python -c "import madmom; print(madmom.__version__)"`; if it fails on numpy 2.5, leave madmom out and use the existing `align.beat_grid` for beats. Record the outcome in `THIRD_PARTY_NOTICES.md`.

- [ ] **Step 2: Write failing tests for pure helpers**

In `tests/test_btc_inference.py`: assert `compute_btc_features` returns shape `(n_frames, 144)` and frame duration `2048/22050` for a tiny generated WAV; assert `idx_to_symbol(0) == "C"`, `idx_to_symbol(13) == "C:min"`, `idx_to_symbol(168) == "X"`, `idx_to_symbol(169) == "N"`; assert `majority_filter([0,1,0,0,0], 3)` returns mostly `0`; assert `predict_sliding_windows` with a stub model returns one index per input frame and uses accumulated votes (two overlapping windows voting for class 1 win).

- [ ] **Step 3: Run the tests and verify they fail**

Run: `.venv/bin/python -m pytest tests/test_btc_inference.py -q`. Expected: FAIL, module missing.

- [ ] **Step 4: Implement `server/btc_inference.py`**

Port the relevant functions from `/tmp/opencode/ChordMiniModel/src/evaluation/utils/{common.py,inference.py}` and `src/utils/chords.py` with the pinned values. Include an MIT attribution header naming the source files and license. `load_btc_model` must read mean/std from the checkpoint (see `src/models/common/checkpoint_loading.py:103`) and raise `FileNotFoundError` for a missing path. No network access at import time.

- [ ] **Step 5: Run tests and verify they pass**

Run: `.venv/bin/python -m pytest tests/test_btc_inference.py -q`. Expected: PASS.

- [ ] **Step 6: Commit**

`git add requirements.txt THIRD_PARTY_NOTICES.md server/btc_inference.py tests/test_btc_inference.py && git commit -m "feat: vendor MIT BTC inference helpers with attribution"`

---

### Task 2: BTC engine behind the opt-in flag

**Files:**
- Create: `server/btc_engine.py`
- Modify: `server/engine.py:83-86` (factory map)
- Test: `tests/test_btc_engine.py`, `tests/test_engine.py`

**Interfaces:**
- Consumes: all helpers from Task 1; `align.beat_grid`, `align.snap_segments`, `engine_module._bpm_from_beats`.
- Produces: `class BTCEngine` with `name = "btc"`, `engine_version = "btc-sl-1"`, `analyze(wav_path: Path) -> AnalysisResult`; factory key `"btc"` in `engine._ENGINE_FACTORIES`.

- [ ] **Step 1: Write failing tests**

`tests/test_btc_engine.py`: `test_btc_engine_requires_checkpoint` monkeypatches `ZCHORD_BTC_CHECKPOINT` to a missing file and expects `FileNotFoundError` mentioning the path; `test_btc_engine_handles_empty_features` stubs the loader and feature computation to return an empty matrix and expects `AnalysisResult(segments == [], bpm is None)`; `test_btc_engine_maps_frames_to_segments` feeds 12 frames of one class and expects one `C` segment with `0 <= start < end`, bounded confidence and `engine == "btc"`. In `tests/test_engine.py`, add `test_engine_factory_is_lazy`: with no torch installed the default `get_engine()` still returns `LegacyEngine`.

- [ ] **Step 2: Run tests and verify they fail**

Run: `.venv/bin/python -m pytest tests/test_btc_engine.py tests/test_engine.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement `BTCEngine` and factory**

`BTCEngine.analyze()` loads the checkpoint via `ZCHORD_BTC_CHECKPOINT`, computes features, predicts frame indices, maps indices to symbols, clamps frames to audio duration, groups consecutive identical labels into `ChordSegment(start, end, chord, confidence)`, snaps boundaries using `align.snap_segments` with `align.beat_grid`, and sets `bpm` from `_bpm_from_beats`. Confidence is vote margin clamped to `[0,1]`, never a probability. Lazy-import torch inside `load_btc_model`; the factory map may name `BTCEngine` without importing torch at module import.

- [ ] **Step 4: Run tests and verify they pass**

Run: `.venv/bin/python -m pytest tests/test_btc_engine.py tests/test_engine.py -q`. Expected: PASS.

- [ ] **Step 5: Commit**

`git add server/btc_engine.py server/engine.py tests/test_btc_engine.py tests/test_engine.py && git commit -m "feat: add opt-in BTC engine"`

---

### Task 3: Key for every engine, meter schema and inference

**Files:**
- Create: `server/meter.py`
- Modify: `server/engine.py` (legacy + BTC), `server/benchmark_v2.py:199-255` (v2 engine), `server/schemas.py:41-59`
- Test: `tests/test_meter.py`, `tests/test_engine.py`, `tests/test_schema_v2.py`

**Interfaces:**
- Produces: `class MeterInfo(BaseModel)` with `signature: str`, `confidence: float`, `bar_times: list[float]`; `estimate_meter(beats: list[float], segments: list[ChordSegment], confidence_threshold: float = 0.35) -> MeterInfo | None`; `AnalysisResult.meter: MeterInfo | None = None`.

- [ ] **Step 1: Write failing tests**

`tests/test_meter.py`: 120 BPM beats at `0,0.5,1.0,...` with chord changes at beats 0 and 4 yields `signature == "4/4"` and `bar_times == [0.0, 2.0, 4.0]`; changes every 3 beats yields `"3/4"`; a single unchanging chord with no evidence returns `None` (threshold test). `tests/test_engine.py`: `test_legacy_engine_populates_key` stubs `server.features.compute_features` and `server.key.estimate_key_regions` and asserts `key` is set; `test_legacy_engine_leaves_key_null_without_evidence` asserts `key is None` when the estimator raises or returns no regions. `tests/test_schema_v2.py`: old JSON without `meter` still validates; a `MeterInfo` round-trips.

- [ ] **Step 2: Run tests and verify they fail**

Run: `.venv/bin/python -m pytest tests/test_meter.py tests/test_engine.py tests/test_schema_v2.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement meter inference and populate key**

`estimate_meter` scores candidate beat counts 2, 3, 4 and 6 by how often chord changes land on candidate downbeats, with a half-bar discount for 4/4; returns `None` below threshold. Add `MeterInfo` to `AnalysisResult`. In all three engines, compute key regions from `compute_features(wav)` and set `key` to the longest region's key, wrapped in `try/except Exception` so a stubbed or unreadable feature stage never breaks analysis. Set `meter = estimate_meter(beats, segments)` where beats are already computed.

- [ ] **Step 4: Run tests and verify they pass**

Run: `.venv/bin/python -m pytest tests/test_meter.py tests/test_engine.py tests/test_schema_v2.py -q`. Expected: PASS.

- [ ] **Step 5: Commit**

`git add server/meter.py server/engine.py server/benchmark_v2.py server/schemas.py tests/ && git commit -m "feat: infer key and meter for every engine"`

---

### Task 4: UI key/meter badge, bar markers, Roman numerals

**Files:**
- Modify: `web/src/types.ts`, `web/src/components/KeyBadge.tsx`, `web/src/components/ChordTimeline.tsx`, `web/src/pages/SongPage.tsx`, `web/src/styles/app.css`
- Create: `web/src/romanNumerals.ts`, `web/src/romanNumerals.test.ts`
- Test: `web/src/components/ChordTimeline.test.tsx`, `web/src/pages/SongPage.test.tsx`

**Interfaces:**
- Consumes: `AnalysisResult.meter`, `AnalysisResult.key` from Task 3 (serialized as camel-free snake_case in JSON).
- Produces: `romanFor(chord: string, key: string | null) -> string` returning the Roman numeral or the input chord when key evidence is missing.

- [ ] **Step 1: Write failing tests**

`web/src/romanNumerals.test.ts`: `romanFor("C", "C") === "I"`, `romanFor("Am", "C") === "vi"`, `romanFor("Bm", null) === "Bm"`. `ChordTimeline.test.tsx`: with `meter={{signature:"4/4",confidence:0.8,bar_times:[0,2]}}` the first and third beat cells carry `is-bar-start`; with `meter=null` none do. `SongPage.test.tsx`: header shows `"4/4"` next to BPM when meter is present and omits it when absent; the Roman toggle changes displayed chord labels to numerals.

- [ ] **Step 2: Run tests and verify they fail**

Run: `npm --prefix web test -- --run romanNumerals.test.ts ChordTimeline.test.tsx SongPage.test.tsx`. Expected: FAIL.

- [ ] **Step 3: Implement UI**

Add `meter` to `web/src/types.ts`; render the signature in `SongPage` header beside BPM; pass `meter` to `ChordTimeline` and mark beats whose time matches a `bar_time` with a subtle `is-bar-start` background (no line). Add `web/src/romanNumerals.ts` and a button in `SongPage` that switches displayed chord symbols via `romanFor` while leaving stored segments and raw predictions untouched.

- [ ] **Step 4: Run tests, build and visual check**

Run: `npm --prefix web test -- --run && npm --prefix web run build`. Expected: PASS. Render `/song/:id` at 1440×900 and 820×1180; confirm no vertical bar line was reintroduced.

- [ ] **Step 5: Commit**

`git add web/src && git commit -m "feat: show detected meter, bar markers and Roman numerals"`

---

### Task 5: Benchmark comparison and promotion gate

**Files:**
- Modify: `server/benchmark_v2.py:257-270,419-500`, `tests/test_benchmark_v2.py`
- Modify: `docs/accuracy-v2.md` (generated report) and `docs/accuracy.md` if needed

**Interfaces:**
- Consumes: `comparison_factories()`, `run_comparison()`, metrics names from Task 3.
- Produces: `promotion_gate(results: dict[str, dict]) -> bool` implementing the spec thresholds; `comparison_factories()` includes `"btc"` only when `ZCHORD_BTC_CHECKPOINT` points to an existing file, with a documented reason otherwise.

- [ ] **Step 1: Write failing tests**

`tests/test_benchmark_v2.py`: with a stub checkpoint file, `comparison_factories()` contains `legacy`, `nnls_v2`, `btc`; without it, `btc` is absent and the legacy/v2 pair is unchanged; `promotion_gate` returns `True` for `{"legacy": {"raw_vocabulary_accuracy": 0.70, "transition_recall": 0.80}, "btc": {"raw_vocabulary_accuracy": 0.73, "transition_recall": 0.795}}` and `False` for a 1 pp gain or a 2 pp transition-recall loss.

- [ ] **Step 2: Run tests and verify they fail**

Run: `.venv/bin/python -m pytest tests/test_benchmark_v2.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement gate and optional BTC factory**

Add `promotion_gate` with the exact thresholds. Extend `comparison_factories()` to add BTC when the checkpoint exists; never call `get_engine()` there. Keep the report explicit that GuitarSet is the only corpus and BTC stays opt-in unless the gate passes.

- [ ] **Step 4: Run tests, then run the real comparison if GuitarSet is installed**

Run: `.venv/bin/python -m pytest tests/test_benchmark_v2.py -q` then `.venv/bin/python -m server.benchmark_v2`. Expected: tests PASS; comparison either produces `docs/accuracy-v2.md` with real numbers or reports `blocked` when GuitarSet is absent. Record the outcome and gate result in the docs.

- [ ] **Step 5: Commit**

`git add server/benchmark_v2.py tests/test_benchmark_v2.py docs/accuracy-v2.md THIRD_PARTY_NOTICES.md && git commit -m "feat: benchmark BTC against legacy with promotion gate"`

---

### Task 6: Full verification and handoff

**Files:** none beyond verification artefacts.

- [ ] **Step 1: Run the complete suites**

Run: `.venv/bin/python -m pytest -q`, `npm --prefix web test -- --run`, `npm --prefix web run build`. Expected: all PASS.

- [ ] **Step 2: Inspect rendered pages**

Using `impeccable shot` with `IMPECCABLE_BROWSER=/home/popsickle/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome`, render `/` and `/song/:id` at 1440×900 and 820×1180. Confirm key/meter badge, bar tint, and no vertical line.

- [ ] **Step 3: Report**

Report root causes, changed files, benchmark/gate result, and which engine is default. Do not flip the default without a passing gate.

- [ ] **Step 4: Commit any verification artefacts**

`git add -A && git commit -m "chore: verify BTC engine integration"`

## Self-review

Spec coverage: key (Task 3), meter/bar (Tasks 3–4), BTC weights (Tasks 1–2), UI adaptations (Task 4), licensed evaluation and gate (Task 5), no Chordify scraping (global constraints), legacy default (Tasks 2 and 5), MIT attribution (Task 1), stored-analysis compatibility (Task 3 tests). No requirement is left without a task.
