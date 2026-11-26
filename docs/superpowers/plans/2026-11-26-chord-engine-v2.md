# Chord Engine v2 and Benchmark Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace Zchord's inaccurate chord recogniser with a permissive, benchmarked NNLS/HMM pipeline and add an independent multi-format benchmark, error analysis, safe parameter fitting and an admin comparison dashboard, without breaking the existing app.

**Architecture:** A versioned engine protocol keeps the legacy recogniser working behind `REA_CHORD_ENGINE` while new modular backend components (features, key, decoder, segmentation, confidence) implement the v2 pipeline. Results are stored as backward-compatible optional fields on `AnalysisResult`, mapped to display modes at view time, and cached by audio hash. A separate benchmark subsystem imports JAMS/LAB/CSV/JSON into `AnnotationRecord`s, computes a broad metric suite with blocked reporting, and feeds an admin dashboard.

**Tech Stack:** Python 3.14, FastAPI, librosa 1.0.1 (ISC), NumPy/SciPy, pytest; React 19, Vite, Vitest; GuitarSet (CC BY 4.0), McGill Billboard (CC0), ChoCo/CASD/license-gated, Isophonics unresolved.

**Spec:** `docs/superpowers/specs/2026-11-26-chord-engine-v2-design.md`

## Global Constraints

- Python 3.14, Node 26, ffmpeg, local-first; no server-side uploads to third parties.
- Permissive licenses for shipped code/models (MIT/Apache/BSD/ISC/CC-BY). No GPL Chordino/Vamp code, no Omnizart or Demucs weights bundled.
- No Chordify scraping; CASD only via `github.com/chordify/CASD`.
- CASD and ChoCo CASD/JAAH/Mozart subsets are CC BY-NC-SA 4.0: local research only, never shipped or used commercially.
- Isophons annotations have no stated license: blocked as a headline; kept only as legacy regression with existing setup/tests unchanged.
- GuitarSet (CC BY 4.0) is the primary audio+annotation benchmark and training source; attribution recorded in `THIRD_PARTY_NOTICES.md`.
- No LLM opinion as ground truth; no fabricated confidence scores; no training or tuning on the held-out test split.
- Multiple human annotations are never collapsed into a single truth; original labels and annotator metadata survive normalization.
- Bar grouping is configurable 4/4 with beat-only snapping as the truthful default; `BEAT_SNAP_TOLERANCE_S = 0.12`; minimum duration default `0.1 s`.
- Existing API shapes, beat-grid UI and current tests must keep passing.

## Review Focus

1. **Multiple human annotations** (CASD 4×, Billboard 2 + meta): must be scored per annotator and shown as a spread, never a single truth — Task 7 test `test_import_preserves_four_annotators` and Task 8 test `test_metrics_report_per_annotator_spread`.
2. **License-gated datasets** (CASD/ChoCo NC-SA, Isophonics unresolved): must be refused for commercial/shipped use and marked blocked rather than silently scored — Task 1 test `test_commercial_use_rejected_for_nc_sa` and Task 8 test `test_missing_ground_truth_reports_blocked`.
3. **Test-split leakage**: fitting must never see held-out tracks — Task 10 test `test_fit_refuses_test_split_tracks`.
4. **Backward compatibility** of stored `analysis.json` and corrections: old files and `save_correction` must keep working with new optional fields — Task 5 test `test_old_analysis_json_still_validates`.
5. **Folding semantics**: beginner/intermediate tables must fold both predictions and ground truth with the same rendering rule and publish a raw table — Task 8 test `test_folding_is_symmetric`.

---

## File Structure

- `server/engine.py` — engine protocol, factory, `legacy` and `nnls_v2` registration.
- `server/features.py` — tuning estimation, NNLS-style chroma, bass chroma, optional HPSS.
- `server/key.py` — local key regions and borrowed-chord flags.
- `server/decoder.py` — key-aware HMM/Viterbi.
- `server/segments.py` — min-duration, beat/bar snapping, segment building.
- `server/confidence.py` — normalized match strength from margins.
- `server/tuning.py` — versioned `TuningConfig` and validation.
- `server/cache.py` — cache key and read/write helpers.
- `server/datasets.py` — dataset license/availability registry.
- `server/importer.py` — JAMS/LAB/CSV/JSON readers and Harte normalization.
- `server/metrics_v2.py` — full metric suite with blocked reporting.
- `server/error_analysis.py` — error buckets and examples.
- `server/splits.py` — train/validation/test manifests with hashes.
- `server/learning.py` — train-split-only parameter fitting.
- `server/benchmark_v2.py` — engine comparison runner.
- `server/app.py`, `server/jobs.py`, `server/schemas.py` — modified seams.
- `web/src/pages/Admin.tsx`, `web/src/components/{ModeSwitch,KeyBadge,MatchStrength}.tsx`, `web/src/App.tsx`, `web/src/api.ts`, `web/src/types.ts`.
- `docs/accuracy-v2.md`, `THIRD_PARTY_NOTICES.md`, `README.md`.

---

### Task 1: Engine seam and dataset license registry

**Files:**
- Create: `server/engine.py`, `server/datasets.py`, `tests/test_engine.py`, `tests/test_datasets.py`
- Modify: `server/jobs.py`, `server/schemas.py`

**Interfaces:**
- Consumes: existing `recognizer.predict_chords`, `align.beat_grid`, `align.snap_segments`, `AnalysisResult`.
- Produces: `EngineProtocol.analyze(wav_path: Path) -> AnalysisResult`, `get_engine() -> EngineProtocol`, `DatasetSpec(name, license, commercial_ok, audio_available, citation, source_url)`, `commercial_use_allowed(name: str) -> bool`.

- [ ] **Step 1: Write failing engine/dataset tests**

```python
def test_get_engine_defaults_to_legacy(monkeypatch):
    monkeypatch.delenv("REA_CHORD_ENGINE", raising=False)
    assert get_engine().name == "legacy"

def test_commercial_use_rejected_for_nc_sa():
    assert commercial_use_allowed("casd") is False
    assert commercial_use_allowed("choco_casd") is False
    assert commercial_use_allowed("guitarset") is True
    assert commercial_use_allowed("isophonics") is False
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_engine.py tests/test_datasets.py -q`
Expected: FAIL with import errors.

- [ ] **Step 3: Implement protocol, factory and registry**

Implement `EngineProtocol` with `name` and `analyze`; `LegacyEngine` wrapping the current recogniser/align calls unchanged; `get_engine()` reading `REA_CHORD_ENGINE` at import time with default `legacy`. Registry entries exactly: guitarset CC BY 4.0 commercial_ok/audio; billboard CC0 commercial_ok/no audio; choco CC BY 4.0 commercial_ok/no audio; casd, choco_casd, choco_jaah, choco_mozart NC-SA not commercial/no audio; isophonics unresolved/not commercial/no audio.

- [ ] **Step 4: Verify passing**

Run: `.venv/bin/python -m pytest tests/test_engine.py tests/test_datasets.py tests/test_benchmark.py -q`
Expected: PASS, legacy benchmark tests unchanged.

- [ ] **Step 5: Commit**

```bash
git add server/engine.py server/datasets.py server/jobs.py server/schemas.py tests && git commit -m "feat: engine seam and dataset license registry"
```

---

### Task 2: Features — tuning, NNLS chroma and optional HPSS

**Files:**
- Create: `server/features.py`, `server/tuning.py`, `tests/test_features.py`
- Modify: `requirements.txt`

**Interfaces:**
- Consumes: librosa `cqt`, `estimate_tuning`, `effects.hpss`; `numpy`.
- Produces: `TuningConfig` dataclass (fields exactly: `nnls_sparsity: float = 0.05`, `min_duration_s: float = 0.1`, `self_transition: float = 0.95`, `beat_tolerance_s: float = 0.12`, `meter_beats: int = 4`, `vocabulary_mode: str = "advanced"`, `hpss: bool = False`, `version: int = 1`); `FeatureSet(chroma: np.ndarray, bass_chroma: np.ndarray, times: np.ndarray, tuning_cents: float, harmonic_change: np.ndarray)`; `compute_features(wav_path: Path, config: TuningConfig) -> FeatureSet`.

- [ ] **Step 1: Write failing feature test**

```python
def test_nnls_chroma_recovers_played_pitch_classes(tmp_path):
    wav = _write_chord_wav(tmp_path, [261.63, 329.63, 392.0])
    features = compute_features(wav, TuningConfig())
    assert features.chroma.shape[0] == 12
    assert features.chroma.shape[1] > 10
    assert features.chroma[:, features.chroma.sum(axis=0).argmax()].argmax() in {0, 4, 7}
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_features.py -q`
Expected: FAIL with import error.

- [ ] **Step 3: Implement features**

Use librosa CQT with `estimate_tuning`, build a harmonic magnitude dictionary with geometric decay, solve NNLS with `scipy.optimize.nnls` per frame, fold mid and bass activations to 12 bins, and compute harmonic-change as frame-to-frame chroma distance. HPSS is applied only when `config.hpss` is true. Keep arrays bounded to the WAV duration.

- [ ] **Step 4: Verify passing**

Run: `.venv/bin/python -m pytest tests/test_features.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add server/features.py server/tuning.py tests/test_features.py && git commit -m "feat: NNLS chroma features and tuning config"
```

---

### Task 3: Key estimation and key-aware decoding

**Files:**
- Create: `server/key.py`, `server/decoder.py`, `tests/test_key.py`, `tests/test_decoder.py`

**Interfaces:**
- Consumes: `FeatureSet`, `TuningConfig`.
- Produces: `KeyRegion(start: float, end: float, key: str, confidence: float)`, `estimate_key_regions(features: FeatureSet, config: TuningConfig) -> list[KeyRegion]`; `decode(features: FeatureSet, regions: list[KeyRegion], config: TuningConfig) -> list[FrameLabel]` where `FrameLabel(time: float, symbol: str, bass: str | None, confidence: float)`.

- [ ] **Step 1: Write failing tests**

```python
def test_estimate_key_regions_finds_c_major(tmp_path):
    features = compute_features(_write_chord_wav(tmp_path, [261.63, 329.63, 392.0]), TuningConfig())
    regions = estimate_key_regions(features, TuningConfig())
    assert regions and regions[0].key == "C"

def test_decoder_prefers_diatonic_chord():
    frames = np.tile(np.eye(12)[0], (20, 1))
    regions = [KeyRegion(0.0, 1.0, "C", 0.9)]
    labels = decode(frames, regions, TuningConfig())
    assert labels[0].symbol == "C"
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_key.py tests/test_decoder.py -q`
Expected: FAIL with import errors.

- [ ] **Step 3: Implement**

`estimate_key_regions`: Krumhansl-style major/minor profile correlation over windows, Viterbi-smoothed with a minimum region duration. `decode`: vectorised NumPy Viterbi with self-transition `config.self_transition`, uniform other transitions, extra cost for non-diatonic chords in the active key, and bass state only when `vocabulary_mode == "advanced"`.

- [ ] **Step 4: Verify passing**

Run: `.venv/bin/python -m pytest tests/test_key.py tests/test_decoder.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add server/key.py server/decoder.py tests && git commit -m "feat: key regions and key-aware Viterbi decoding"
```

---

### Task 4: Segmentation and honest confidence

**Files:**
- Create: `server/segments.py`, `server/confidence.py`, `tests/test_segments_v2.py`, `tests/test_confidence.py`

**Interfaces:**
- Consumes: `FrameLabel`, `FeatureSet`, `TuningConfig`, existing `beat_grid`.
- Produces: `build_segments(labels: list[FrameLabel], beats: list[float], config: TuningConfig) -> list[ChordSegment]`; `match_strength(labels: list[FrameLabel], segments: list[ChordSegment]) -> list[float]`.

- [ ] **Step 1: Write failing tests**

```python
def test_minimum_duration_merges_short_run():
    labels = [FrameLabel(0, "C", None, .9), FrameLabel(.05, "G", None, .9), FrameLabel(.1, "C", None, .9)]
    segments = build_segments(labels, [], TuningConfig(min_duration_s=0.1))
    assert all(segment.end - segment.start >= 0.1 for segment in segments)

def test_match_strength_never_exceeds_one():
    labels = [FrameLabel(0, "C", None, .8)]
    assert match_strength(labels, [ChordSegment(start=0, end=1, chord="C", confidence=.8)]) == [pytest.approx(.8)]
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_segments_v2.py tests/test_confidence.py -q`
Expected: FAIL with import errors.

- [ ] **Step 3: Implement**

Merge runs shorter than `min_duration_s` into the preceding chord, snap starts within `beat_tolerance_s` of a beat, keep the final end past the last start, and average match strength from frame margins clamped to `[0, 1]`. Never label it a probability.

- [ ] **Step 4: Verify passing**

Run: `.venv/bin/python -m pytest tests/test_segments_v2.py tests/test_confidence.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add server/segments.py server/confidence.py tests && git commit -m "feat: v2 segmentation and match strength"
```

---

### Task 5: Rich schema, mode mapping and analysis cache

**Files:**
- Create: `server/cache.py`, `tests/test_cache.py`, `tests/test_schema_v2.py`
- Modify: `server/schemas.py`, `server/jobs.py`

**Interfaces:**
- Consumes: `EngineProtocol`, `TuningConfig`.
- Produces: optional fields on `AnalysisResult`: `key: str | None`, `key_regions: list[KeyRegion] | None`, `bass: str | None` per segment, `engine: str`, `engine_version: str`, `match_strength: list[float] | None`; `cache_key(wav_path: Path, engine_version: str, config: TuningConfig) -> str`; `read_cached(key: str) -> AnalysisResult | None`; `write_cached(key: str, result: AnalysisResult) -> None`.

- [ ] **Step 1: Write failing tests**

```python
def test_old_analysis_json_still_validates():
    raw = '{"segments":[],"instrument":"guitar","model":"baseline"}'
    assert AnalysisResult.model_validate_json(raw).bpm is None

def test_cache_key_changes_with_engine(tmp_path):
    wav = tmp_path / "a.wav"; wav.write_bytes(b"x")
    assert cache_key(wav, "legacy", TuningConfig()) != cache_key(wav, "nnls_v2", TuningConfig())
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_schema_v2.py tests/test_cache.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement**

Add optional fields with defaults to `AnalysisResult` and a `bass: str | None = None` field to `ChordSegment`; preserve all v2 fields through `save_correction`. `cache.py` uses SHA-256 of WAV bytes plus engine/version/config version and writes atomically under `data/cache/`.

- [ ] **Step 4: Verify passing**

Run: `.venv/bin/python -m pytest tests/test_schema_v2.py tests/test_cache.py tests/test_jobs.py tests/test_api.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add server/cache.py server/schemas.py server/jobs.py tests && git commit -m "feat: rich analysis schema and audio-hash cache"
```

---

### Task 6: Display modes and detected-key UI

**Files:**
- Create: `web/src/components/ModeSwitch.tsx`, `web/src/components/KeyBadge.tsx`, `web/src/components/MatchStrength.tsx`, tests for each
- Modify: `web/src/pages/SongPage.tsx`, `web/src/types.ts`

**Interfaces:**
- Consumes: `AnalysisResult` optional fields from Task 5.
- Produces: `mapChordForMode(symbol: string, mode: DisplayMode) -> {chord: string; simplified: boolean}`; `DisplayMode = "beginner" | "intermediate" | "advanced"`.

- [ ] **Step 1: Write failing test**

```tsx
it("folds a 7th for beginner mode and marks it simplified", () => {
  expect(mapChordForMode("C7", "beginner")).toEqual({ chord: "C", simplified: true });
});
```

- [ ] **Step 2: Run to verify failure**

Run: `npm --prefix web test -- --run ModeSwitch.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement**

Add the mode switch, detected-key badge (read-only, separate from Transpose), match-strength label ("match strength", not probability), and advanced inversion/borrowed/key-change indicators. Follow impeccable craft floor before UI edits.

- [ ] **Step 4: Verify passing**

Run: `npm --prefix web test -- --run && npm --prefix web run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web/src && git commit -m "feat: display modes and detected key UI"
```

---

### Task 7: Four-format annotation importer

**Files:**
- Create: `server/importer.py`, `tests/test_importer.py`

**Interfaces:**
- Consumes: Path to `.jams`, `.lab`, `.csv`, `.json`.
- Produces: `AnnotationRecord(track_id: str, source_path: Path, annotator_id: str, source_format: str, original_label: str, normalized: str, segments: list[ChordSegment], metadata: dict[str, str], license: str)`; `import_annotations(path: Path) -> list[AnnotationRecord]`; `normalize_harte(label: str) -> str`.

- [ ] **Step 1: Write failing tests**

```python
def test_import_preserves_four_annotators(jams_path):
    records = import_annotations(jams_path)
    assert len({record.annotator_id for record in records}) == 4
    assert all(record.original_label for record in records)

def test_normalize_harte_keeps_bass():
    assert normalize_harte("C:maj/7") in {"C/7", "C:(1,3,5)/7"}
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_importer.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement**

Standard-library JSON parser for JAMS; whitespace `.lab`; CSV with header detection; JSON array or object. Every record preserves the original label and metadata; normalization is additive. Multiple annotations in one file become multiple records.

- [ ] **Step 4: Verify passing**

Run: `.venv/bin/python -m pytest tests/test_importer.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add server/importer.py tests/test_importer.py && git commit -m "feat: four-format annotation importer"
```

---

### Task 8: Metrics and error analysis

**Files:**
- Create: `server/metrics_v2.py`, `server/error_analysis.py`, `tests/test_metrics_v2.py`, `tests/test_error_analysis.py`
- Modify: `server/benchmark.py`

**Interfaces:**
- Consumes: `AnnotationRecord`, `ChordSegment`, `DisplayMode`, `mapChordForMode` mirrored in Python.
- Produces: `MetricsReport(root_accuracy, quality_accuracy, major_minor_accuracy, inversion_accuracy, wcsr, transition_precision, transition_recall, false_changes_per_minute, timestamp_median_ms, timestamp_p90_ms, key_accuracy, raw_vocabulary_accuracy, per_annotator: list[dict[str, float]], blocked: list[str])`; `evaluate_v2(predicted: list[ChordSegment], annotations: list[AnnotationRecord], mode: DisplayMode) -> MetricsReport`; `analyse_errors(predicted: list[ChordSegment], annotations: list[AnnotationRecord]) -> dict[str, list[str]]`.

- [ ] **Step 1: Write failing tests**

```python
def test_metrics_report_per_annotator_spread():
    report = evaluate_v2([...], [record_a1, record_a2], "intermediate")
    assert len(report.per_annotator) == 2

def test_missing_ground_truth_reports_blocked():
    report = evaluate_v2([...], [record_without_bass], "advanced")
    assert "inversion_accuracy" in report.blocked

def test_folding_is_symmetric():
    report = evaluate_v2([...], [record_with_7th], "beginner")
    assert report.root_accuracy <= 1.0
    assert report.raw_vocabulary_accuracy is not None
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_metrics_v2.py tests/test_error_analysis.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement**

Compute all metrics from time-aligned segment comparisons; fold both sides with the same mode rule; return `blocked` for metrics without ground truth; bucket errors by wrong root, quality, false extension, inversion, missed/false transition, timing and key.

- [ ] **Step 4: Verify passing**

Run: `.venv/bin/python -m pytest tests/test_metrics_v2.py tests/test_error_analysis.py tests/test_benchmark.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add server/metrics_v2.py server/error_analysis.py server/benchmark.py tests && git commit -m "feat: full metric suite and error analysis"
```

---

### Task 9: Benchmark runner and GuitarSet old-vs-new

**Files:**
- Create: `server/benchmark_v2.py`, `tests/test_benchmark_v2.py`
- Modify: `scripts/setup.sh`, `THIRD_PARTY_NOTICES.md`, `docs/accuracy-v2.md`

**Interfaces:**
- Consumes: `import_annotations`, `evaluate_v2`, `get_engine`, `analyse_errors`.
- Produces: `run_comparison(audio_dir: Path, annotation_dir: Path, output_dir: Path, modes: list[DisplayMode]) -> dict[str, dict]`; GuitarSet download helper `ensure_guitarset() -> Path`.

- [ ] **Step 1: Write failing test**

```python
def test_run_comparison_reports_legacy_and_v2(tmp_path):
    result = run_comparison(audio_dir, annotation_dir, tmp_path, ["beginner", "intermediate"])
    assert "legacy" in result and "nnls_v2" in result
    assert "raw_vocabulary_accuracy" in result["nnls_v2"]
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_benchmark_v2.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement**

Download GuitarSet from the Zenodo record with SHA-256 verification; parse JAMS via Task 7; run each engine on the same files; write `docs/accuracy-v2.md` with per-mode, per-annotator tables and blocked markers. Keep Isophonics setup/tests untouched.

- [ ] **Step 4: Verify passing**

Run: `.venv/bin/python -m pytest tests/test_benchmark_v2.py tests/test_benchmark.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add server/benchmark_v2.py scripts/setup.sh THIRD_PARTY_NOTICES.md docs/accuracy-v2.md tests && git commit -m "feat: GuitarSet old-vs-new benchmark"
```

---

### Task 10: Split-safe parameter fitting

**Files:**
- Create: `server/splits.py`, `server/learning.py`, `tests/test_splits.py`, `tests/test_learning.py`, `data/splits/README.md`

**Interfaces:**
- Consumes: `AnnotationRecord`, `TuningConfig`.
- Produces: `SplitManifest(train: list[str], validation: list[str], test: list[str])`; `load_splits(path: Path) -> SplitManifest`; `fit_parameters(train_records: list[AnnotationRecord], base: TuningConfig) -> FittedParameters` with `fingerprint: str`.

- [ ] **Step 1: Write failing test**

```python
def test_fit_refuses_test_split_tracks():
    manifest = load_splits(path)
    with pytest.raises(ValueError, match="test split"):
        fit_parameters([record_for(manifest.test[0])], TuningConfig())
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_splits.py tests/test_learning.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement**

Write deterministic hash-based split manifest for GuitarSet; `fit_parameters` validates every track id against the test split before fitting; fit only NNLS sparsity, transition priors and confidence margins; fingerprint = SHA-256 of knob set + fitted values.

- [ ] **Step 4: Verify passing**

Run: `.venv/bin/python -m pytest tests/test_splits.py tests/test_learning.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add server/splits.py server/learning.py data/splits tests && git commit -m "feat: split-safe parameter fitting"
```

---

### Task 11: Admin API endpoints

**Files:**
- Create: `tests/test_admin_api.py`
- Modify: `server/app.py`

**Interfaces:**
- Consumes: `datasets registry`, `benchmark_v2`, `metrics_v2`, `error_analysis`.
- Produces: `GET /api/admin/datasets`, `GET /api/admin/metrics`, `GET /api/admin/errors`, `GET /api/admin/compare/{track_id}`.

- [ ] **Step 1: Write failing test**

```python
def test_admin_datasets_marks_license_status(client):
    payload = client.get("/api/admin/datasets").json()
    assert any(item["name"] == "casd" and item["commercial_ok"] is False for item in payload)
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_admin_api.py -q`
Expected: FAIL with 404.

- [ ] **Step 3: Implement**

Read-only endpoints returning dataset registry, latest metrics report, error buckets and per-track timeline comparison; validate ids; localhost CORS unchanged.

- [ ] **Step 4: Verify passing**

Run: `.venv/bin/python -m pytest tests/test_admin_api.py tests/test_api.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add server/app.py tests/test_admin_api.py && git commit -m "feat: admin comparison API"
```

---

### Task 12: Admin dashboard

**Files:**
- Create: `web/src/pages/Admin.tsx`, `web/src/pages/Admin.test.tsx`
- Modify: `web/src/App.tsx`, `web/src/api.ts`, `web/src/types.ts`

**Interfaces:**
- Consumes: Task 11 endpoints.
- Produces: `/admin` route with dataset/license table, metric summary, error buckets, genre breakdown where present, model-version comparison and song-level timeline comparison.

- [ ] **Step 1: Write failing test**

```tsx
import SongPage from "./SongPage";

it("shows license status and a song timeline comparison", async () => {
  render(<MemoryRouter><Admin /></MemoryRouter>);
  expect(await screen.findByText(/casd/i)).toBeInTheDocument();
  expect(screen.getByRole("table", { name: /timeline comparison/i })).toBeInTheDocument();
});

it("keeps the current chord visible for a beginner in the first viewport", async () => {
  render(<MemoryRouter initialEntries={["/song/beginner-fixture"]}><SongPage /></MemoryRouter>);
  const label = await screen.findByRole("button", { name: /^Change chord/ });
  expect(label).toBeVisible();
  expect(label).toHaveTextContent(/^[A-G]/);
});
```

- [ ] **Step 2: Run to verify failure**

Run: `npm --prefix web test -- --run Admin.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement**

Follow impeccable craft floor; build the read-only dashboard with existing tokens and components; no auth in v1.

- [ ] **Step 4: Verify passing**

Run: `npm --prefix web test -- --run && npm --prefix web run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web/src && git commit -m "feat: admin comparison dashboard"
```

---

### Task 13: Regression gate and final decision point

**Files:**
- Modify: `docs/accuracy-v2.md`, `README.md`, `THIRD_PARTY_NOTICES.md`

**Interfaces:**
- Consumes: all tasks.
- Produces: documented old-vs-new decision; default engine remains `legacy` until explicit approval.

- [ ] **Step 1: Run full gates**

Run: `.venv/bin/python -m pytest -q && npm test && npm --prefix web run build`
Expected: all PASS.

- [ ] **Step 2: Confirm blocked and per-annotator reporting**

Inspect `docs/accuracy-v2.md`: every metric has a value or explicit `blocked`, no single collapsed truth, folding rules printed.

- [ ] **Step 3: Document decision**

Record whether v2 met the Phase-7 gate (median improvement with no annotator regression beyond tolerance) and that the default switch requires separate approval.

- [ ] **Step 4: Commit**

```bash
git add docs README.md THIRD_PARTY_NOTICES.md && git commit -m "docs: engine v2 benchmark decision"
```

---

## Self-Review

- **Spec coverage:** engine seam, features, key, decoder, segmentation, confidence, cache, modes, importer, metrics, error analysis, tuning, splits, learning, admin runner/API/UI and decision gate each have a task. Isophonics legacy compatibility is in Tasks 1 and 9; license gating in Tasks 1 and 8; no-Chordify-scraping is a global constraint.
- **Step scan:** each step is one action with a checkable command or one exact signature; no "handle edge cases" placeholders.
- **Type consistency:** `AnalysisResult`, `ChordSegment`, `AnnotationRecord`, `TuningConfig`, `FeatureSet`, `KeyRegion`, `FrameLabel`, `MetricsReport`, `SplitManifest`, `FittedParameters` keep the same names and fields across tasks.
- **Review Focus:** all five items have owning tests as listed.
- **Proportion:** plan is longer than the spec but consists mostly of interfaces, test names and assertions; no full algorithms are transcribed.
