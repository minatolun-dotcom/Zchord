# Final whole-branch review — fix report

Branch: `zchord-implementation`. Both Important findings fixed in one wave; the
explicitly deferred minors (match-strength staleness, absolute source path,
blocked zero buckets, schemas import cost, decision wording, Transpose label)
were intentionally left untouched.

## Fix 1 — "legacy" comparison columns followed the production feature flag

**Root cause.** `server/benchmark_v2.py` built its factory map with
`engine_module.get_engine` and `server/app.py` did the same for admin compare.
`get_engine()` follows `REA_CHORD_ENGINE`, so with the documented
`REA_CHORD_ENGINE=nnls_v2` opt-in both "legacy" and "nnls_v2" factories returned
`NNLSV2Engine`. `_analysed()` derives the cache key from the *instance's*
`name`/`engine_version`, so both columns shared one cache entry and printed
identical numbers; admin compare likewise labelled two identical nnls_v2
timelines as legacy vs v2. Benchmark tests stub `get_engine`, which is why the
existing suite missed it.

**Change.**
- Added `benchmark_v2.comparison_factories()`, returning explicit
  `(engine_module.LegacyEngine, "1")` and `(NNLSV2Engine, "2")` pairs, with a
  docstring forbidding `get_engine()` in comparisons. `run_comparison()` now
  uses that map; admin compare uses the same map, so the two sites cannot drift.
- Removed the now-unused `engine as engine_module` import from `admin_compare`.

**Covering tests.**
- `tests/test_benchmark_v2.py::test_comparison_factories_ignore_the_feature_flag`
  sets `engine._ENGINE_NAME = "nnls_v2"` (via monkeypatch), confirms
  `get_engine().name == "nnls_v2"`, then asserts the two factories yield
  names `legacy`/`nnls_v2`, distinct cache keys, and distinct cached results
  through the real `_analysed()` path.
- `tests/test_admin_api.py::test_admin_compare_legacy_is_not_the_selected_engine`
  sets the same flag, writes distinct legacy/`nnls_v2` GuitarSet cache entries,
  and asserts the compare response shows legacy `G` vs v2 `Am` rather than two
  identical v2 timelines.

Both tests fail against the previous factory selection and pass after the fix.
Verified indirectly: with the flag set, the shared-key defect collapses both
columns to the v2 entry, which the new assertions reject.

## Fix 2 — production jobs never used the audio-hash cache

**Root cause.** `server/jobs.py::start_job` called
`engine.get_engine().analyze(wav_path)` directly. `cache.py` was only used by
benchmark/admin compare, so re-uploading identical audio repeated the full
NNLS/key/Viterbi cost; spec goal "Cache analyses by audio hash + engine
version" was unmet.

**Change.** `start_job` now builds
`cache.cache_key(wav, instance.name, getattr(instance, "engine_version", "1"), TuningConfig())`
(four arguments, per controller ruling), checks `cache.read_cached()` before
analysing, and writes with `cache.write_cached()` on a miss — all inside the
existing try/except so cache errors still mark the job failed rather than
crashing the background task. The cache stores raw engine output only:
`analysis.json` stays authoritative for corrections (`save_correction` is
unchanged and never writes to the cache).

**Covering test.**
- `tests/test_jobs.py::test_start_job_reuses_cached_analysis_for_identical_audio`
  runs two jobs with identical WAV bytes under a counting engine and asserts
  `analyze` is called once, both songs are READY with equal analyses, and the
  cache file under the four-argument key exists.

**Test-isolation adjustment.** `tests/test_api.py` reuses the same tiny WAV in
several tests; once production caching was enabled, an earlier successful job
made the deliberately failing analysis succeed from cache. Its autouse fixture
now isolates `cache.CACHE_DIR` per test (alongside `DATA_DIR`), restoring the
intended failure semantics without changing the test itself.

## Verification (all run from the worktree root)

| Command | Output |
|---|---|
| `.venv/bin/python -m pytest -q` | `436 passed, 1 warning in 7.43s` (Starlette `httpx` deprecation notice only) |
| `npm test` | `436 passed, 1 warning in 9.49s` |
| `npm --prefix web run build` | `tsc --noEmit && vite build`: 60 modules transformed, `✓ built in 2.11s` |

The first full run before the `test_api.py` isolation change reported
`1 failed, 435 passed` (`test_analysis_failure_marks_job_failed`); the fixture
fix above resolved it, and the reruns are clean. No other files were changed.
