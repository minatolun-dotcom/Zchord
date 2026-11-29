# Performance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cut analysis wait from ~58 s/42 s to under 20 s on the profiled 4-minute song with no key-accuracy regression, then trim browser weight.

**Architecture:** Compute CQT chroma once and feed both chord prediction and key detection; decimate NNLS frames only in the v2 engine. Keep other engines and stored reports unchanged. Measure on a pinned real song with a reproducible script; apply browser splits only after the analysis target is proven.

**Tech Stack:** Python 3.14, NumPy 2.5.5, SciPy 1.18.1, librosa 1.0.1, pytest 9.2.0; React 19, Vite 6, Vitest 3.

**Spec:** `docs/superpowers/specs/2026-11-29-performance-design.md`

## Global Constraints

- Default engine stays `legacy`; no engine identity or stored-segment schema change.
- Strict key gate: per-annotator median `key_accuracy` ≥ current exactly; any drop reverts the chroma key path.
- NNLS decimation is v2-only; all other `compute_features` callers use factor 1.
- No torch import at server startup; no new runtime dependency.
- Pinned workload: `data/songs/48d43837b1e1e631a7bec0a9d1d333ca/audio.wav`, cold cache.
- TDD per task; full Python + web suites and web build before each commit.

## Review Focus

- Double CQT: key detection must reuse the chroma computed for chords, not recompute it — pinned in Task 2 timing test.
- Key quality: enharmonic/borrowed regions must not visibly change — pinned by per-annotator benchmark and UI smoke test in Task 2.
- Opt-in engine leakage: decimation must not touch BTC/hybrid or stored reports — pinned in Task 3.
- Cache invalidation: a new tuning knob must invalidate old v2 analyses deterministically — pinned in Task 3.
- Browser weight: admin code must not load on the song route — pinned in Task 4.

---

### Task 1: Reproducible timing harness

**Files:**
- Create: `scripts/profile_analysis.py`
- Create: `tests/test_profile_analysis.py`
- Create: `docs/performance-results.md`

**Interfaces:**
- Produces: `time_engine(engine_name: str, wav_path: Path, cache_dir: Path | None = None) -> dict` with keys `engine`, `seconds`, `segments`.

- [ ] **Step 1: Failing test**

```python
def test_time_engine_reports_seconds_and_segments(tmp_path):
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"RIFF")
    stub = types.SimpleNamespace(name="stub", analyze=lambda path: SimpleNamespace(segments=[1, 2]))
    result = time_engine_callable(stub, wav)
    assert result["engine"] == "stub" and result["segments"] == 2
    assert result["seconds"] >= 0
```

- [ ] **Step 2: Run it to fail** (`pytest tests/test_profile_analysis.py -q`, expect `ImportError`).

- [ ] **Step 3: Implement** — CLI with `--wav` (default the pinned song), `--engines` (default `legacy,nnls_v2,learned`), `--output` doc path; writes a markdown table with per-engine seconds and segment counts. `time_engine_callable` is the injectable core; cold cache means a fresh `cache.CACHE_DIR` per run.

- [ ] **Step 4: Run it on the pinned song**, record the baseline in `docs/performance-results.md` (58 s / 42 s / 4.8 s from this machine), commit.

- [ ] **Step 5: Commit** — `feat: add reproducible analysis timing harness`.

### Task 2: Legacy key detection from shared chroma

**Files:**
- Modify: `server/recognizer.py:48-177`
- Modify: `server/key.py`
- Modify: `server/engine.py:47-87`
- Modify: `tests/test_engine.py`, `tests/test_key.py`
- Modify: `docs/performance-results.md`

**Interfaces:**
- Consumes: `recognizer.load_audio`, `recognizer.SAMPLE_RATE`
- Produces:
  - `compute_chroma(audio: np.ndarray) -> tuple[np.ndarray, np.ndarray]`
  - `predict_chords(wav_path: Path, chroma: np.ndarray | None = None, times: np.ndarray | None = None) -> list[FramePrediction]`
  - `key.estimate_key_regions_from_chroma(chroma: np.ndarray, times: np.ndarray, config: TuningConfig) -> list[KeyRegion]`

- [ ] **Step 1: Failing tests**

```python
def test_predict_chords_accepts_precomputed_chroma(monkeypatch, tmp_path):
    # patch load_audio, call predict_chords(wav, chroma=known, times=known)
    # assert recognizer.chroma_cqt was NOT called again

def test_key_regions_from_chroma_matches_nnls_path_on_synthetic_chroma():
    # one clear C-major chroma stream; both paths return regions with key "C"

def test_legacy_analyze_calls_cqt_once(monkeypatch, tmp_path):
    # patch compute_chroma to count calls; analyze returns a result and count == 1
```

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement** — extract the CQT/chroma block from `predict_chords` into `compute_chroma`; `predict_chords` accepts optional precomputed arrays. Add chroma-based key estimator reusing the existing 24 profiles and Viterbi smoother. `LegacyEngine.analyze` loads audio and chroma once, passes them into both stages; `_detect_key` takes arrays instead of a path. Keep the old NNLS key path callable as `estimate_key_regions` for the gate.

- [ ] **Step 4: Gate** — run `python -m server.benchmark_v2` and compare per-annotator median `key_accuracy` with the recorded baseline. If any drop, revert this task's key path and record the decision; do not proceed with a regression.

- [ ] **Step 5: Verify** — full Python suite, timing script on the pinned song (<20 s), web build.

- [ ] **Step 6: Commit** — `perf: detect legacy key from the chroma already computed`.

### Task 3: v2-only NNLS decimation

**Files:**
- Modify: `server/features.py`
- Modify: `server/tuning.py`
- Modify: `server/benchmark_v2.py`
- Modify: `tests/test_features.py`, `tests/test_tuning.py`, `tests/test_benchmark_v2.py`
- Modify: `docs/performance-results.md`

**Interfaces:**
- Consumes: `features.compute_features(wav, config) -> FeatureSet`
- Produces:
  - `compute_features(wav_path: Path, config: TuningConfig, nnls_decimate: int = 1) -> FeatureSet`
  - `TuningConfig.nnls_decimate: int = 4`, `version: int = 3`
  - `NNLSV2Engine` passes its config's decimation factor; all other callers pass 1.

- [ ] **Step 1: Failing tests**

```python
def test_decimation_keeps_feature_shapes(tmp_path):
    full = compute_features(wav, cfg, nnls_decimate=1)
    fast = compute_features(wav, cfg, nnls_decimate=4)
    assert fast.chroma.shape == full.chroma.shape
    assert np.isfinite(fast.chroma).all()

def test_only_v2_uses_decimation(monkeypatch):
    # patch compute_features to record nnls_decimate
    # LegacyEngine/BTCEngine calls record 1; NNLSV2Engine records 4
```

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement** — in `compute_features`, run NNLS on indices `::nnls_decimate` and linearly interpolate intermediate frames for both mid and bass chroma; keep `harmonic_change` and times aligned. Add the config field, validation `1 <= factor <= 16`, bump `version` to 3. Update `test_tuning.py` field list/defaults and `test_cache.py` version sentinel.

- [ ] **Step 4: Gate** — run the GuitarSet benchmark; if raw/recall/false-change regress beyond the existing gate, reduce factor (4 → 2 → 1) and re-run; record the chosen factor.

- [ ] **Step 5: Verify** — full Python suite, timing script (<20 s), web build.

- [ ] **Step 6: Commit** — `perf: decimate NNLS frames in the v2 engine only`.

### Task 4: Browser weight after analysis target

**Files:**
- Modify: `web/src/App.tsx`
- Modify: `web/src/pages/SongPage.tsx`
- Create: `web/src/pages/Admin.lazy.tsx`
- Modify: `web/src/pages/Admin.test.tsx`, `web/src/pages/SongPage.test.tsx`
- Modify: `docs/performance-results.md`

**Interfaces:**
- Produces: lazy `AdminRoute` exported from `Admin.lazy.tsx`; SongPage's `bars` memo keyed on stable inputs.

- [ ] **Step 1: Failing tests** — Admin module is not imported on the song route (mock dynamic import, assert not called); bar grid recomputation does not occur when only `currentTime` changes within the same bar.

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement** — wrap Admin in `React.lazy` + `Suspense` in `App.tsx`; memoize `bars` with `useMemo` on `displaySegments, beatSeconds, beatsPerBar, activeBar`; keep all behavior.

- [ ] **Step 4: Measure** — rerun web build and CDP first-viewport; record JS size delta in `docs/performance-results.md`. If the JS delta is <10 kB, drop the lazy split and record why (YAGNI).

- [ ] **Step 5: Verify** — web suite, build, Python suite.

- [ ] **Step 6: Commit** — `perf: lazy-load admin and memoize the bar grid`.

## Self-Review

Spec coverage: profiling, shared chroma, strict key gate, v2-only decimation, opt-in isolation, cache invalidation, browser weight and recorded results each have a task. No TBDs; signatures consistent across tasks. The strict gate has an explicit revert path; the browser split has a YAGNI exit.
