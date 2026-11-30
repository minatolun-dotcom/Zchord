# Stage 2 Learned Engine and Improvement Loop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Beat the measured Chord.ai baseline on real GuitarSet audio by training our own chord/beat model and looping train → benchmark → improve until the target is met or improvement plateaus.

**Architecture:** A research baseline script first produces comparable numbers from externally supplied Chord.ai TFLite models. A training pipeline turns GuitarSet human annotations plus locally pseudo-labeled songs into 0.128 s-step features with the recovered 16 kHz/128-mel configuration and augmentation. A compact torch model predicts the 9-quality vocabulary plus bass and beats. An opt-in `learned` engine and a loop script close the cycle; all weights and pseudo-labels stay in gitignored `data/`.

**Tech Stack:** Python 3.14, torch 2.15 CPU, NumPy 2.5.5, librosa 1.0.1, `ai-edge-litert` 2.4.1 (research only), GuitarSet CC BY 4.0, yt-dlp for optional downloads.

**Spec:** `docs/superpowers/specs/2026-11-29-chord-accuracy-and-simplification-design.md` (including the Stage 2 decisions addendum).

## Global Constraints

- No Chord.ai code, weights, JSON assets or demo files are committed. TFLite models are supplied by path and used only for local research/pseudo-labeling.
- Only human annotations are used for scoring. Pseudo-labels are training data only.
- `data/models/`, `data/pseudo/`, `data/extra/` are gitignored; verify before committing.
- Default engine stays `legacy`; `learned` is opt-in via `REA_CHORD_ENGINE=learned` until explicit approval.
- GuitarSet SHA-256 pins stay unchanged; blocked metrics stay `BLOCKED`, never zero.
- TDD: each task writes a failing test first; every task ends with a commit.

## Review Focus

- Time alignment: predictions at 0.128 s steps versus annotation segment times must be compared by time, not index — pinned in Task 1.
- Enharmonic/spelling folding: `Gb`/`F#` and complex suffixes must use `server.simplify.fold_symbol` on both sides — pinned in Task 1.
- Held-out integrity: training must never use the test split; a leak would fabricate a win — pinned in Task 3.
- Missing checkpoint or extra audio must degrade to `BLOCKED`/empty, never a fabricated score — pinned in Tasks 4 and 5.
- Loop termination: the loop must stop on target or plateau, with every iteration logged — pinned in Task 5.

---

### Task 1: Comparable Chord.ai baseline measurement

**Files:**
- Modify: `scripts/chordai_baseline.py`
- Modify: `tests/test_chordai_baseline.py`
- Create: `docs/accuracy-chordai-baseline-results.md`

**Interfaces:**
- Produces: `frame_accuracy(predicted: list[tuple[float, str]], truth: list[tuple[float, str]]) -> tuple[float, float]` returning (raw, simple9) time-aligned accuracies; `main(argv)` exits 0 and writes both numbers.

- [ ] **Step 1: Write failing tests**

```python
def test_frame_accuracy_is_time_aligned_not_index_aligned():
    predicted = [(0.0, "C"), (0.128, "G")]
    truth = [(0.0, "C"), (0.5, "G")]
    raw, simple = frame_accuracy(predicted, truth)
    assert raw == 1.0 and simple == 1.0

def test_frame_accuracy_folds_enharmonics_and_extensions():
    raw, simple = frame_accuracy([(0.0, "Gbm")], [(0.0, "F#")])
    assert raw < 1.0 and simple == 1.0
```

- [ ] **Step 2: Run them to verify they fail** (`pytest tests/test_chordai_baseline.py -q`, expect `ImportError`).

- [ ] **Step 3: Implement time-aligned scoring**

For each `(time, symbol)` prediction, find the annotation segment whose `[start, end)` contains `time`; score raw string equality and `fold_symbol` equality separately. Count unmatched prediction times as wrong and annotated time with no prediction as wrong. Keep the `APPROXIMATE BASELINE` banner and add that alignment is time-based.

- [ ] **Step 4: Run the baseline on all 360 GuitarSet tracks**

Use the documented command with the external TFLite paths. Write `docs/accuracy-chordai-baseline-results.md` with raw and simple9 medians per annotator, track count and the exact command. Mark it `APPROXIMATE BASELINE`, not a Zchord claim.

- [ ] **Step 5: Run all tests and commit** (`.venv/bin/python -m pytest -q`; commit with message `feat: measure a comparable Chord.ai baseline`).

### Task 2: Pseudo-label extra songs with the local models

**Files:**
- Create: `server/pseudo_label.py`
- Create: `tests/test_pseudo_label.py`
- Create: `data/extra/.gitignore` (local-only artifacts)

**Interfaces:**
- Consumes: `server.beats.estimate_beats`, `scripts.chordai_baseline.build_features`
- Produces: `pseudo_label_song(wav_path: Path, model_paths: dict[str, Path]) -> list[dict]` with keys `time`, `chord`, `bass`, `beat`; `write_pseudo_labels(records, path: Path) -> int`.

- [ ] **Step 1: Failing test** — a stub TFLite-free test that checks `write_pseudo_labels` produces one JSON object per line and that a missing model path returns `[]` without raising.

- [ ] **Step 2: Run it to verify it fails**.

- [ ] **Step 3: Implement** — reuse the feature path, run the chord-sequence model in 400-step blocks, decode via `labels_info.json`, attach beats from `estimate_beats(..., "plp")`, and write JSONL under `data/pseudo/`. No model bytes are copied.

- [ ] **Step 4: Label the 6 existing `data/songs/*/audio.wav` tracks**, then download a small set of additional songs with `yt-dlp` into gitignored `data/extra/` if the model's labels look degenerate; record counts in the commit message.

- [ ] **Step 5: Full suite and commit**.

### Task 3: Training data pipeline with held-out split

**Files:**
- Create: `server/training_data.py`
- Create: `tests/test_training_data.py`

**Interfaces:**
- Produces: `build_examples(audio_dir: Path, annotation_dir: Path, pseudo_dir: Path, split_ids: set[str], config: TuningConfig) -> tuple[np.ndarray, np.ndarray]` returning `(features, labels)` shaped `(n, 1, 128, 16)` and `(n,)` class indices over `CANONICAL_ROOTS × SIMPLIFIED_QUALITIES + N`.

- [ ] **Step 1: Failing test** — synthetic WAV + JAMS + pseudo JSONL; assert `len(features) == len(labels)`, every label is a valid class index, and a track id in the test split contributes zero examples when `split_ids` excludes it.

- [ ] **Step 2: Run it to verify it fails**.

- [ ] **Step 3: Implement** — use `build_features` for audio, GuitarSet chord JAMS for human labels (agreement-only frames), pseudo JSONL for extra songs, transposition ±8 semitones, gain/EQ perturbation seeded deterministically. Load `data/splits/train.json`; the test split is never passed in.

- [ ] **Step 4: Full suite and commit**.

### Task 4: Train the model and add the opt-in engine

**Files:**
- Create: `server/learned_model.py`, `server/learned_engine.py`
- Create: `tests/test_learned_model.py`, `tests/test_learned_engine.py`
- Modify: `server/engine.py` (factory only)

**Interfaces:**
- Produces: `train_model(features: np.ndarray, labels: np.ndarray, epochs: int, seed: int) -> torch.nn.Module`; `save_checkpoint(model, path: Path) -> None`; `LearnedEngine` conforming to `EngineProtocol` with `name="learned"`.

- [ ] **Step 1: Failing tests** — a tiny synthetic dataset trains for two epochs and reduces loss; a missing checkpoint raises a clear error; the factory selects `learned` only when `REA_CHORD_ENGINE=learned`.

- [ ] **Step 2: Run them to verify they fail**.

- [ ] **Step 3: Implement** — compact CNN + 2-layer BiLSTM head (128 hidden) over 16-frame mel groups, 109-class output plus 12-way bass head; CPU-only, deterministic seeds; checkpoint written to `data/models/learned.pt` (gitignored). Engine loads checkpoint, runs windows, decodes with `fold_symbol`-compatible labels, reuses `build_segments`.

- [ ] **Step 4: Full suite and commit**.

### Task 5: The improvement loop and stopping rule

**Files:**
- Create: `scripts/improve_loop.py`
- Create: `tests/test_improve_loop.py`
- Create: `docs/accuracy-iterations.md`

**Interfaces:**
- Produces: `run_iteration(config: dict) -> dict` (train, benchmark, log); `should_stop(history: list[dict], baseline: dict, patience: int) -> bool`.

- [ ] **Step 1: Failing tests** — `should_stop` returns True when the target is beaten, True after `patience` iterations with <1% improvement, False otherwise; a missing checkpoint makes `run_iteration` return `BLOCKED`.

- [ ] **Step 2: Run them to verify they fail**.

- [ ] **Step 3: Implement** — each iteration trains with different seeded knobs (epochs, learning rate, augmentation strength), evaluates on held-out GuitarSet tracks through `NNLSV2Engine`-style scoring with the `learned` engine, appends a row to `docs/accuracy-iterations.md`, and stops on target or plateau.

- [ ] **Step 4: Run at least three iterations on the real data**; report raw/simple9 accuracy, transition recall, false changes/minute, timestamp error and beat F1 beside the Chord.ai baseline.

- [ ] **Step 5: Final verification and commit** — full Python and web suites, web build, and the GuitarSet benchmark report regenerated with the best engine; commit with the measured result.

## Self-Review

Spec coverage: every Stage 2 decision has a task; the baseline target is measured before any training; pseudo-labels are training-only; held-out scoring is pinned; the loop has explicit stop conditions. No step leaves a TBD. Types are consistent across tasks (`fold_symbol`, `build_features`, `estimate_beats`, `frame_accuracy`, `LearnedEngine`).
