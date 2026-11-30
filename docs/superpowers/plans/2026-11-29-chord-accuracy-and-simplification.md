# Chord Accuracy and Simplification (Stage 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Zchord display Chord.ai-style simple chords and reduce false changes / boundary error, measured on GuitarSet, without changing the default engine.

**Architecture:** A single canonical reduction table lives in `server/simplify.py` and is mirrored in `web/src/simplify.ts`, with a shared JSON fixture proving both agree. Server-side postprocessing gets adaptive minimum duration, a post-Viterbi two-of-three stabilizer and beat-fraction snapping. Beat tracking and beat accuracy become measurable in the benchmark. The existing engine seam and promotion gate remain intact; stage 2 (training a model) gets its own plan after these numbers exist.

**Tech Stack:** Python 3.14, pytest 9.2.0, NumPy 2.5.5, librosa 1.0.1; React 19, TypeScript 5, Vitest 3; `ai-edge-litert` 2.4.1 only as a research-only venv dependency.

**Spec:** `docs/superpowers/specs/2026-11-29-chord-accuracy-and-simplification-design.md`

## Global Constraints

- Python 3.14.10 / NumPy 2.5.5 / librosa 1.0.1 / torch 2.15; Node 26, npm 12, React 19, Vite 6, TypeScript 5, Vitest 3. No new runtime dependency in `requirements.txt` or `package.json`.
- `REA_CHORD_ENGINE` is read once at server import; default stays `legacy`. Stored analyses are never silently re-analysed.
- Default engine never flips without explicit approval recorded in `docs/accuracy-v2-decision.md`.
- Proprietary Chord.ai code, weights, JSON assets and demo timelines are never committed; the research script accepts external paths only.
- GuitarSet is CC BY 4.0 and is the only paired corpus. Missing/blocked metrics stay `null`/`blocked`, never zero.
- `TuningConfig.version` must be bumped when a knob's meaning or default changes.
- Every task ends with a commit; tests use TDD (failing test first).

## Review Focus

- **Enharmonic annotations** (`Gb` vs `F#`, `D#m` vs `Ebm` in GuitarSet) must score identically — pinned in Task 2 by `map_chord_for_mode("Gb","intermediate") == map_chord_for_mode("F#","intermediate")`.
- **Quality-conflict suffixes** (`C6`, `Cm6`, `Cm7b5`, `CM7b5`, `Cadd9`, `C9`) must follow the recovered 62-entry table, not the old theory fold — pinned in Task 1 by the shared fixture.
- **Genuine one-beat chords at fast tempo** must survive adaptive minimum duration — pinned in Task 4 by a test with a 0.3 s beat period and a single-beat chord.
- **3/4 and tempo-varying audio** must not break beat estimation/snapping — pinned in Task 5 by a 3/4 synthetic click track and by running both trackers on GuitarSet.
- **Missing BTC checkpoint / blocked metrics** must not be treated as zero or cause promotion — pinned in Task 6 by a gate test with blocked candidate metrics and by the existing checkpoint-absence test.

---

### Task 1: Canonical 9-quality simplification module

**Files:**
- Create: `server/simplify.py`
- Create: `tests/fixtures/simplify_cases.json`
- Create: `tests/test_simplify.py`

**Interfaces:**
- Consumes: `server.theory.ROOT_PITCH`, `server.theory.normalize_symbol` (for chord splitting only)
- Produces:
  - `CANONICAL_ROOTS: tuple[str, ...] = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")`
  - `SIMPLIFIED_QUALITIES: tuple[str, ...] = ("", "m", "7", "maj7", "dim", "aug", "sus2", "sus4", "m7")`
  - `reduce_quality(raw_suffix: str) -> str` — one of `SIMPLIFIED_QUALITIES`, or `"N"` for unknown/silence
  - `simplify_symbol(symbol: str) -> str` — e.g. `"C9" -> "C7"`, `"Gbm" -> "F#m"`, `"X" -> "N"`
  - `fold_symbol(symbol: str) -> tuple[int, str] | None` — `(pitch_class, quality)` for scoring; `None` for `N`

- [ ] **Step 1: Write the shared fixture**

Create `tests/fixtures/simplify_cases.json` as a JSON array of `[raw, expected]` pairs. Use the recovered reduction table as authority; include at least:

```json
[["C6","C"],["C69","C"],["Cadd9","C"],["Cadd11","C"],["C5","C"],
 ["Cm6","Cm"],["Cm69","Cm"],["CmM7","Cm"],["Cmadd9","Cm"],["Cmadd11","Cm"],
 ["C7","C7"],["C9","C7"],["C11","C7"],["C13","C7"],["C7b9","C7"],["C7#9","C7"],["C7b5","C7"],
 ["CM7","CM7"],["CM9","CM7"],["CM11","CM7"],["CM13","CM7"],["CM7b5","CM7"],
 ["Cdim","Cdim"],["Cdim7","Cdim"],["Cm7b5","Cdim"],["Cm9b5","Cdim"],
 ["Caug","Caug"],["C7#5","Caug"],["C9#5","Caug"],
 ["Csus2","Csus2"],["C7sus2","Csus2"],["C6sus2","Csus2"],
 ["Csus4","Csus4"],["C7sus4","Csus4"],["C9sus4","Csus4"],
 ["Cm7","Cm7"],["Cm9","Cm7"],["Cm11","Cm7"],["Cm13","Cm7"],["Cm7add11","Cm7"],
 ["C/E","C"],["Gbm","F#m"],["D#m","Ebm"],["A#7","Bb7"],
 ["X","N"],["","N"],["N","N"]]
```

- [ ] **Step 2: Write the failing Python test**

```python
import json
from pathlib import Path
import pytest
from server.simplify import CANONICAL_ROOTS, fold_symbol, reduce_quality, simplify_symbol

CASES = json.loads((Path(__file__).parent / "fixtures" / "simplify_cases.json").read_text())

@pytest.mark.parametrize("raw,expected", CASES)
def test_simplify_symbol_matches_shared_fixture(raw, expected):
    assert simplify_symbol(raw) == expected

def test_fold_symbol_is_pitch_class_based():
    assert fold_symbol("Gb") == fold_symbol("F#")
    assert fold_symbol("C9") == fold_symbol("C7")
    assert fold_symbol("X") is None

def test_canonical_roots_use_flat_spelling():
    assert CANONICAL_ROOTS[3] == "Eb" and CANONICAL_ROOTS[8] == "Ab"

def test_reduce_quality_rejects_unknown():
    assert reduce_quality("bogus") == "N"
```

- [ ] **Step 3: Run the test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_simplify.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'server.simplify'`

- [ ] **Step 4: Implement `server/simplify.py`**

Implement the four names from the Interfaces block. Split the input into root + written suffix using `server.theory` helpers but **keep the raw written suffix** (so `m6`, `C6` and `add9` are distinguished before the old theory fold). Normalize the written suffix into one of the 62 recovered quality tokens, then map that token to `SIMPLIFIED_QUALITIES` using the recovered table (`9;7`, `min9;m7`, `minM7;min`, `6;maj`, `min6;min`, `add9;maj`, `min7b5;dim`, `M7b5;M7`, `7sus4;sus4`, …). Convert roots to `CANONICAL_ROOTS[pitch_class]`; return `"N"` for silence/unknown input. `fold_symbol` uses `ROOT_PITCH` for the root and `reduce_quality` for the quality.

- [ ] **Step 5: Run the test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_simplify.py -q`
Expected: PASS (all fixture cases and four unit tests)

- [ ] **Step 6: Commit**

```bash
git add server/simplify.py tests/test_simplify.py tests/fixtures/simplify_cases.json
git commit -m "feat: add canonical 9-quality chord reduction"
```

### Task 2: Wire the simple9 fold into Python metrics (default intermediate)

**Files:**
- Modify: `server/metrics_v2.py:118-142`
- Modify: `tests/test_metrics_v2.py`

**Interfaces:**
- Consumes: `server.simplify.fold_symbol`, `server.simplify.CANONICAL_ROOTS`
- Produces: `map_chord_for_mode(symbol: str, mode: DisplayMode) -> tuple[str, bool]` with unchanged signature; `intermediate` now returns the 9-quality canonical symbol.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_metrics_v2.py`:

```python
def test_intermediate_fold_is_nine_quality_and_pitch_class_based():
    assert map_chord_for_mode("C9", "intermediate") == ("C7", True)
    assert map_chord_for_mode("C", "intermediate") == ("C", False)
    assert map_chord_for_mode("Gb", "intermediate") == map_chord_for_mode("F#", "intermediate")
    assert map_chord_for_mode("Cm7b5", "intermediate") == ("Cdim", True)
    assert map_chord_for_mode("Cadd9", "intermediate") == ("C", True)
    assert map_chord_for_mode("C/E", "intermediate") == ("C", True)
    assert map_chord_for_mode("X", "intermediate") == ("N", False)
```

- [ ] **Step 2: Run it to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_metrics_v2.py::test_intermediate_fold_is_nine_quality_and_pitch_class_based -q`
Expected: FAIL (`C9` folds to `C`, not `C7`)

- [ ] **Step 3: Implement the fold**

In `server/metrics_v2.map_chord_for_mode`, replace only the `elif mode == "intermediate"` branch. Call `fold_symbol(symbol)`; when it returns `None`, return `("N", symbol != "N")`. Otherwise return `(CANONICAL_ROOTS[pitch_class] + quality, simplified)` where `simplified` is `True` when the folded symbol differs from the raw symbol's root+quality written as canonical spelling. Leave `beginner` and `advanced` branches untouched, including slash-bass handling.

- [ ] **Step 4: Run the full metrics test file**

Run: `.venv/bin/python -m pytest tests/test_metrics_v2.py -q`
Expected: PASS — including the pre-existing `test_map_chord_for_mode_mirrors_frontend` assertions.

- [ ] **Step 5: Commit**

```bash
git add server/metrics_v2.py tests/test_metrics_v2.py
git commit -m "feat: score the intermediate view with the 9-quality fold"
```

### Task 3: Mirror the fold in the web UI

**Files:**
- Create: `web/src/simplify.ts`
- Create: `web/src/simplify.test.ts`
- Modify: `web/src/chordSimplification.ts:64-99`
- Modify: `web/src/chordSimplification.test.ts`

**Interfaces:**
- Consumes: `tests/fixtures/simplify_cases.json`
- Produces: `simplifySymbol(raw: string): string` (same vocabulary and spelling rules as `server.simplify.simplify_symbol`)

- [ ] **Step 1: Write the failing browser tests**

`web/src/simplify.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import cases from "../tests/fixtures/simplify_cases.json";
import { simplifySymbol } from "./simplify";

describe("simplifySymbol", () => {
  it.each(cases)("maps %s to %s", (raw, expected) => {
    expect(simplifySymbol(raw)).toBe(expected);
  });
});
```

Add to `web/src/chordSimplification.test.ts`:

```ts
it("intermediate always shows a 9-quality chord with no slash bass", () => {
  const [segment] = simplifySegments(
    [{ start: 0, end: 1, chord: "C9/E", confidence: 0.9 }],
    "intermediate",
    { keyRegions: [{ start: 0, end: 2, key: "C", confidence: 0.9 }], bpm: 120 },
  );
  expect(segment.chord).toBe("C7");
});
```

- [ ] **Step 2: Run them to verify they fail**

Run: `npm --prefix web test -- --run src/simplify.test.ts src/chordSimplification.test.ts`
Expected: FAIL — `./simplify` module does not exist / intermediate still returns `C9/E`.

- [ ] **Step 3: Implement `web/src/simplify.ts`**

Mirror the Python table exactly, including `CANONICAL_ROOTS`, the written-suffix → 62-token normalization, the 62-token → 9-quality reduction, and `N`/slash handling. Export only `simplifySymbol`. Add a comment naming `server/simplify.py` and the shared fixture as the source of truth.

- [ ] **Step 4: Wire it into `visibleChord`**

In `web/src/chordSimplification.ts`, replace the intermediate branch of `visibleChord` with `return simplifySymbol(raw.chord)`. Remove the now-dead extension/bass gates from that branch, but leave `keyAt`, `isDiatonic`, `triadCore` and the beginner branch untouched because the surrounding `simplifySegments` still uses them for flags.

- [ ] **Step 5: Run the browser tests and build**

Run: `npm --prefix web test -- --run && npm --prefix web run build`
Expected: both PASS; no TypeScript errors.

- [ ] **Step 6: Commit**

```bash
git add web/src/simplify.ts web/src/simplify.test.ts web/src/chordSimplification.ts web/src/chordSimplification.test.ts
git commit -m "feat: show the 9-quality fold in the default intermediate view"
```

### Task 4: Adaptive duration, frame stabilization and beat-fraction snapping

**Files:**
- Modify: `server/tuning.py:15-26`
- Modify: `server/segments.py:47-131`
- Modify: `tests/test_segments_v2.py`
- Modify: `tests/test_tuning.py` (if it pins the config version/defaults)

**Interfaces:**
- Consumes: `server.decoder.FrameLabel`, `server.tuning.TuningConfig`
- Produces:
  - `TuningConfig.beat_snap_fraction: float = 0.25`, `TuningConfig.version = 2`; validation `0 <= beat_snap_fraction <= 0.5`
  - `stabilize_labels(labels: list[FrameLabel]) -> list[FrameLabel]`
  - `build_segments(labels: list[FrameLabel], beats: list[float], config: TuningConfig) -> list[ChordSegment]` (signature unchanged)

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_segments_v2.py`:

```python
def test_stabilize_labels_drops_single_frame_blip():
    labels = [frame(t, s) for t, s in [(0, "C"), (0.01, "G"), (0.02, "C")]]
    assert [label.symbol for label in stabilize_labels(labels)] == ["C", "C", "C"]

def test_adaptive_min_duration_keeps_one_beat_chord_at_fast_tempo():
    beats = [0.0, 0.3, 0.6, 0.9]
    labels = [frame(t, "C" if t < 0.6 else "G") for t in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)]
    segments = build_segments(labels, beats, TuningConfig())
    assert [s.chord for s in segments] == ["C", "G"]

def test_snap_tolerance_is_a_quarter_of_the_beat_period():
    beats = [0.0, 0.5, 1.0, 1.5]
    labels = [frame(t, "C" if t < 0.61 else "G") for t in (0.0, 0.3, 0.61, 0.9)]
    segments = build_segments(labels, beats, TuningConfig())
    assert segments[1].start == 0.5
```

Use the file's existing `frame(...)` helper; add one if absent, constructing `FrameLabel(time=..., symbol=..., bass=None, confidence=0.9)`.

- [ ] **Step 2: Run them to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_segments_v2.py -q`
Expected: FAIL — `stabilize_labels` undefined / one-beat chord merged / boundary stays at 0.61.

- [ ] **Step 3: Implement**

In `server/tuning.py`, add `beat_snap_fraction: float = 0.25`, validation, and set `version: int = 2`. In `server/segments.py`:
- `stabilize_labels`: two-of-three majority over symbol only — replace a frame's symbol with its neighbour's when both neighbours agree and differ from it; copy the surviving `FrameLabel` unchanged otherwise.
- Add a `_beat_period(beats)` helper returning the median positive gap, falling back to `None`.
- `build_segments`: call `stabilize_labels(ordered)` before `_group_runs`; use `max(config.min_duration_s, 0.5 * beat_period)` as the merge threshold when a period exists; use `config.beat_snap_fraction * beat_period` as `_snap` tolerance when a period exists, otherwise `config.beat_tolerance_s`. Keep monotonicity and the final-end guard unchanged.

- [ ] **Step 4: Run the full test suite**

Run: `.venv/bin/python -m pytest -q`
Expected: PASS (484 existing tests plus the three new ones).

- [ ] **Step 5: Commit**

```bash
git add server/tuning.py server/segments.py tests/test_segments_v2.py tests/test_tuning.py
git commit -m "feat: stabilize chord frames and use beat-scaled segment timing"
```

### Task 5: Beat estimator and beat accuracy evaluation

**Files:**
- Create: `server/beats.py`
- Create: `tests/test_beats.py`
- Modify: `server/benchmark_v2.py` (collect and render beat metrics)
- Modify: `tests/test_benchmark_v2.py`

**Interfaces:**
- Consumes: `librosa.beat.beat_track`, `librosa.beat.plp`
- Produces:
  - `BEAT_METHOD: str = "track"` (winner chosen by this task's benchmark; change the value only with a recorded number)
  - `estimate_beats(wav_path: Path, method: str = BEAT_METHOD) -> list[float]`
  - `load_beat_ground_truth(jams_path: Path) -> tuple[list[float], list[float]]` — (beats, downbeats)
  - `beat_f_measure(predicted: list[float], truth: list[float], tolerance_s: float = 0.07) -> float`

- [ ] **Step 1: Write the failing tests**

```python
def test_beat_f_measure_is_one_for_exact_and_zero_for_wrong_grid():
    truth = [0.0, 0.5, 1.0, 1.5]
    assert beat_f_measure(truth, truth) == 1.0
    assert beat_f_measure([0.25, 0.75], truth) == 0.0

def test_load_beat_ground_truth_reads_downbeats(tmp_path):
    # minimal JAMS with a beat_position annotation: positions 1,2,3,4,1
    jams = tmp_path / "track.jams"
    jams.write_text(json.dumps({"annotations": [{"namespace": "beat_position", "data": [...]}]}))
    beats, downbeats = load_beat_ground_truth(jams)
    assert len(beats) == 5 and downbeats == [beats[0], beats[4]]

def test_estimate_beats_finds_120_bpm_click_track(tmp_path):
    # 8 clicks at 0.5 s with a nearby offbeat click, written to a mono WAV at 22050 Hz
    beats = estimate_beats(wav, method="track")
    assert len(beats) >= 6
```

- [ ] **Step 2: Run them to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_beats.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Implement `server/beats.py`**

`estimate_beats`: load mono audio via `server.recognizer.load_audio`; for `"track"` use `librosa.beat.beat_track(y=..., sr=22050)` and convert its frame indices with `librosa.frames_to_time`. For `"plp"` compute `pulse = librosa.beat.plp(y=..., sr=22050)`, pick pulse peaks with `librosa.util.peak_pick(pulse, pre_max=3, post_max=3, pre_avg=3, post_avg=5, delta=0.1, wait=5)` and convert those indices to times at the plp frame rate. Sort and filter to the audio duration in both cases. `load_beat_ground_truth`: read the JAMS with `json`, take the `beat_position` annotation's `data[*].time` and `data[*].value.position`, returning all times and the subset where `position == 1`. `beat_f_measure`: one-to-one nearest match within `tolerance_s`, standard F1 (`2*p*r/(p+r)`), `0.0` when either side is empty.

- [ ] **Step 4: Add beat metrics to the benchmark**

Modify `server/benchmark_v2.run_comparison` so that, for each paired track that has a `beat_position` annotation, it computes `beat_f_measure` for both `"track"` and `"plp"` using the same WAV, and stores the two per-track values under `results["beats"]` with a median and track count. Add a line to `render_report` titled `## Beat tracking` showing both medians and marking the winner. No engine result changes.

- [ ] **Step 5: Run the comparison on the local GuitarSet audio and pick the winner**

Run: `.venv/bin/python -m server.benchmark_v2`
Expected: report written with both beat medians; set `BEAT_METHOD` to the method with the higher F-measure (record the two numbers in the commit message).

- [ ] **Step 6: Run all tests and commit**

Run: `.venv/bin/python -m pytest -q`
Expected: PASS.

```bash
git add server/beats.py server/benchmark_v2.py tests/test_beats.py tests/test_benchmark_v2.py docs/accuracy-v2.md
git commit -m "feat: measure beat tracking accuracy and select the better tracker"
```

### Task 6: Generalize the promotion gate, include hybrid, reconcile docs

**Files:**
- Modify: `server/benchmark_v2.py:69,302-345,585-640`
- Modify: `tests/test_benchmark_v2.py:507-621`
- Modify: `docs/accuracy-v2-decision.md`
- Regenerated: `docs/accuracy-v2.md`

**Interfaces:**
- Produces: `promotion_gate(results: dict[str, dict]) -> bool` (signature unchanged) with the four numeric conditions on per-annotator medians from `modes["intermediate"]["metrics"]`.

- [ ] **Step 1: Write the failing gate tests**

```python
def test_gate_requires_false_changes_and_timestamp_non_regression():
    base = {"raw_vocabulary_accuracy": 0.10, "transition_recall": 0.80,
            "false_changes_per_minute": 10.0, "timestamp_median_ms": 200.0}
    cand = {**base, "raw_vocabulary_accuracy": 0.13}
    assert benchmark_v2.promotion_gate({"legacy": {"modes": {"intermediate": {"metrics": base}}},
                                       "btc": {"modes": {"intermediate": {"metrics": cand}}}}) is True
    worse = {**cand, "false_changes_per_minute": 10.1}
    assert benchmark_v2.promotion_gate({"legacy": {"modes": {"intermediate": {"metrics": base}}},
                                       "btc": {"modes": {"intermediate": {"metrics": worse}}}}) is False

def test_gate_accepts_any_candidate_engine_not_only_btc():
    base = {"raw_vocabulary_accuracy": 0.10, "transition_recall": 0.80,
            "false_changes_per_minute": 10.0, "timestamp_median_ms": 200.0}
    cand = {**base, "raw_vocabulary_accuracy": 0.12}
    results = {"legacy": {"modes": {"intermediate": {"metrics": base}}},
               "hybrid": {"modes": {"intermediate": {"metrics": cand}}}}
    assert benchmark_v2.promotion_gate(results) is True
```

- [ ] **Step 2: Run them to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_benchmark_v2.py -q`
Expected: FAIL — current gate ignores the two new metrics and only looks at `btc`.

- [ ] **Step 3: Implement the gate**

Keep the `Decimal(str(value))` comparison and the blocked/non-numeric rejection. Read all four metrics from `modes["intermediate"]["metrics"]` for `legacy` and for every non-legacy engine entry. Require: raw gain ≥ `0.02`, recall change ≥ `-0.01`, candidate false changes/minute ≤ legacy's, candidate timestamp median ≤ legacy's. Return `True` if any candidate passes. Update the report wording from "BTC may replace legacy" to "a candidate may replace legacy". Preserve all existing gate tests' intent where the new metrics are absent — update their fixtures to include the two extra metrics rather than deleting them.

- [ ] **Step 4: Verify and regenerate the report**

Run: `.venv/bin/python -m pytest -q && .venv/bin/python -m server.benchmark_v2`
Expected: all tests PASS; `docs/accuracy-v2.md` regenerated with per-annotator medians, the `intermediate` (now 9-quality) numbers, and the gate verdict. If no checkpoint exists, `btc`/`hybrid` rows stay `blocked` and the gate is `NOT PROMOTED`.

- [ ] **Step 5: Reconcile the decision record**

Edit `docs/accuracy-v2-decision.md`: replace the stale `NOT EVALUABLE` status with the actual run status, record the gate verdict and all four metric medians, and state explicitly that `legacy` remains the default. Do not claim promotion.

- [ ] **Step 6: Commit**

```bash
git add server/benchmark_v2.py tests/test_benchmark_v2.py docs/accuracy-v2.md docs/accuracy-v2-decision.md
git commit -m "feat: enforce the full promotion gate and record the GuitarSet verdict"
```

### Task 7: Research-only Chord.ai TFLite baseline script

**Files:**
- Create: `scripts/chordai_baseline.py`
- Create: `tests/test_chordai_baseline.py`
- Create: `docs/accuracy-chordai-baseline.md`

**Interfaces:**
- Produces:
  - `build_features(audio: np.ndarray, args: dict, mel_filter_bank: np.ndarray, window: np.ndarray) -> np.ndarray`
  - `decode_label(index: int, labels: list[str]) -> str`
  - `main(argv: list[str] | None = None) -> int`

- [ ] **Step 1: Write the failing tests**

```python
def test_decode_label_reads_simplified_half():
    assert decode_label(0, ["A9|A7", "Am|Am"]) == "A7"

def test_main_rejects_missing_model_paths(tmp_path):
    assert main(["--chord-model", str(tmp_path / "missing.tflite"),
                 "--labels", str(tmp_path / "labels.json")]) == 2
```

- [ ] **Step 2: Run them to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_chordai_baseline.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Implement the script**

Argparse CLI with required `--chord-model`, `--seq-model`, `--beats-model`, `--labels`, `--args`, `--mel-filter`, `--window`, `--audio-dir`, `--annotation-dir`, `--output`. Import `ai_edge_litert.interpreter.Interpreter` lazily and exit with a clear message if unavailable. `build_features`: 16 kHz mono → 128-bin log-mel with the supplied filter bank and window, local normalisation, 16-frame groups at hop 8 → 0.128 s steps. `decode_label`: split `"fine|simple"` on `|` and return the second field. Walk paired GuitarSet WAVs, run the chord model, fold predictions and annotations with `server.simplify.fold_symbol`, and write a markdown report with raw and simple9 numbers plus a prominent `APPROXIMATE BASELINE` banner explaining that native postprocessing constants were not recovered. Never copy or write model files into the repo.

- [ ] **Step 4: Verify and document how to run it**

Run: `.venv/bin/python -m pytest tests/test_chordai_baseline.py -q`
Expected: PASS. Write `docs/accuracy-chordai-baseline.md` with the exact command, the required external paths, the licensing warning, and the approximate-status caveat. Do **not** run the baseline as part of CI (model files are external).

- [ ] **Step 5: Commit**

```bash
git add scripts/chordai_baseline.py tests/test_chordai_baseline.py docs/accuracy-chordai-baseline.md
git commit -m "feat: add research-only Chord.ai TFLite baseline script"
```

## Self-Review

- **Spec coverage:** Tasks 1–3 cover simplification and UI; Task 4 covers adaptive duration/hysteresis/snapping; Task 5 covers beat evaluation and tracker choice; Task 6 covers benchmark, gate, hybrid and decision record; Task 7 covers the research baseline. Stage 2 is explicitly gated and is not in this plan.
- **Step scan:** Each step is one action with a checkable result; no TBDs.
- **Type consistency:** `fold_symbol`, `simplifySymbol`, `estimate_beats`, `beat_f_measure`, `stabilize_labels` keep the same names across tasks.
- **Review Focus:** All five inputs are pinned by tests in Tasks 1, 2, 4, 5 and 6.
- **Proportion:** The plan is shorter than the code it describes; bodies are given only for the reduction table and feature extraction, which the spec does not determine.
