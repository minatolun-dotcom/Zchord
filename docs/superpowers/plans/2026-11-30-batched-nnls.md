# Batched NNLS Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the per-frame SciPy NNLS loop with a batched NumPy solver, shipping only if GuitarSet accuracy metrics do not regress.

**Architecture:** `server/features.py` gains a selectable solver; the exact SciPy path remains for the gate. Implement behind a default that stays `"scipy"` until the benchmark passes, then flip the default and bump config version. No other engine, schema or UI change.

**Tech Stack:** Python 3.14, NumPy 2.5.5, SciPy 1.18.1, pytest 9.2.0.

**Spec:** `docs/superpowers/specs/2026-11-29-batched-nnls-design.md`

## Global Constraints

- No new dependency; no engine default change; no stored-segment schema change.
- Strict gate: per-annotator medians for key_accuracy, raw_vocabulary_accuracy, transition_recall no lower than exact; false_changes_per_minute no higher.
- `nnls_decimate` stays independent and v2-only.
- Config version bumps once when the shipped default flips.
- TDD per task; full Python + web suites before each commit.

## Review Focus

- Numerical equivalence: batched and exact activations must agree on real audio, not just synthetic vectors — pinned in Task 1.
- Edge frames: last frame, short signals and zero-energy frames must stay finite and aligned — pinned in Task 1.
- Solver isolation: the exact path remains selectable for gate and debugging — pinned in Task 2.
- Gate honesty: a regression in any of the four metrics blocks the default flip — pinned in Task 2.
- Cache identity: the version bump must invalidate old analyses deterministically — pinned in Task 3.

---

### Task 1: Selectable batched solver

**Files:**
- Modify: `server/features.py:97-175`
- Modify: `tests/test_features.py`

**Interfaces:**
- Produces: `compute_features(wav_path: Path, config: TuningConfig, nnls_decimate: int = 1, solver: str = "scipy") -> FeatureSet`; `solver` accepts `"scipy"` and `"batched"`.

- [ ] **Step 1: Failing tests**

```python
def test_batched_solver_agrees_with_scipy_on_excerpt(tmp_path):
    # real-excerpt WAV fixture; compare folded chroma per frame with np.allclose(atol=0.05)

def test_batched_solver_handles_short_and_silent_signals(tmp_path):
    # zero WAV and 0.2s WAV; finite outputs, same shapes as scipy
```

- [ ] **Step 2: Run them to verify they fail** (`pytest tests/test_features.py -q`).

- [ ] **Step 3: Implement** — `_nnls_batched(magnitudes, dictionary, iterations=50)` precomputes `D.T @ D` and `D.T @ V`, initializes `X` at 0.01, applies multiplicative updates, and returns the activation matrix. `compute_features` dispatches on `solver`; all downstream sparsity, chroma folding, bass and harmonic-change logic stays shared. Unknown solver raises `ValueError`.

- [ ] **Step 4: Verify** — tests pass; full Python suite; web suite unaffected.

- [ ] **Step 5: Commit** — `feat: add selectable batched NNLS solver`.

### Task 2: GuitarSet gate for the batched solver

**Files:**
- Create: `scripts/nnls_solver_gate.py`
- Create: `tests/test_nnls_solver_gate.py`
- Modify: `docs/performance-results.md`

**Interfaces:**
- Consumes: `compute_features(..., solver=...)`, `benchmark_v2._paired_tracks`, `evaluate_v2`
- Produces: `compare_solvers(pairs: list, count: int, step: int) -> dict` with per-solver per-metric medians.

- [ ] **Step 1: Failing tests** — `median_of` ignores non-numeric values; `compare_solvers` returns both `"scipy"` and `"batched"` keys on stub pairs.

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement** — script runs both solvers over a deterministic GuitarSet sample, uses `evaluate_v2(..., "intermediate")` on each engine result, records the four gate metrics and timing, and writes the comparison table to `docs/performance-results.md`.

- [ ] **Step 4: Run the gate on real audio** with at least 9 paired tracks. If any metric regresses, stop, record the result, and keep the exact default. No default flip on regression.

- [ ] **Step 5: Verify** — tests, full suites.

- [ ] **Step 6: Commit** — `feat: gate the batched NNLS solver on real GuitarSet audio`.

### Task 3: Ship the default and invalidate old analyses

**Files:**
- Modify: `server/features.py` (default `solver="batched"`)
- Modify: `server/tuning.py` (`version: int = 4`)
- Modify: `tests/test_features.py`, `tests/test_cache.py`, `docs/performance-results.md`

**Interfaces:**
- Produces: shipped default `"batched"`; exact path still available via `solver="scipy"`.

- [ ] **Step 1: Failing tests** — default call produces batched-like activations on a real excerpt; `test_cache.py` sentinel uses `version=5`; field/default list pins `version == 4`.

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement** — flip the default, bump config version, update test sentinels, record before/after timings and gate verdict in the results doc.

- [ ] **Step 4: Verify** — full Python suite, web suite, web build, timing harness on the profiled song; expected legacy and v2 both well under the earlier 20 s target if the gate passed.

- [ ] **Step 5: Commit** — `perf: ship the batched NNLS solver`.

## Self-Review

Spec coverage: solver selection, real-audio agreement, strict four-metric gate, default flip and cache invalidation each have a task. No TBDs; signatures consistent. The gate has an explicit stop on regression.
