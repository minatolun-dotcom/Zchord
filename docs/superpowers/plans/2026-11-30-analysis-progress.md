# Analysis Progress Stepper Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the analysing song page communicate progress with a stable step list, per-step detail and a live elapsed hint without changing backend progress values.

**Architecture:** `AnalysisProgress` maps the server's `progress_stage` string to one of five steps, renders an ordered list with `aria-current="step"`, and keeps a local elapsed-seconds timer. The truthful percentage bar stays unchanged. No engine or schema change.

**Tech Stack:** React 19, TypeScript 5, Vitest 3, existing CSS tokens.

**Spec:** `docs/superpowers/specs/2026-11-30-analysis-progress-design.md`

## Global Constraints

- Frontend only: `AnalysisProgress.tsx`, `app.css`, tests.
- No invented percentage, no engine/stage change, no new dependency.
- `role="status"`, `aria-live="polite"` and keyboard focus order preserved.
- One amber accent and existing dark tokens unchanged.

## Review Focus

- Long "Finding chords" stage must not read as a hang — pinned by the elapsed hint test.
- Unknown or missing stage must not fabricate a label — pinned by the fallback test.
- Screen readers must announce the active step once — pinned by an `aria-current` test.
- Reduced motion must keep the text hint without pulsing — pinned by CSS/test check.
- The truthful percentage must still render — pinned by the existing bar test.

---

### Task 1: Stepper, detail copy and elapsed hint

**Files:**
- Modify: `web/src/components/AnalysisProgress.tsx`
- Modify: `web/src/components/AnalysisProgress.test.tsx`
- Modify: `web/src/styles/app.css`

**Interfaces:**
- Consumes: `progress?: number | null`, `stage?: string | null`
- Produces: same props; internal `STEPS` list of `{ label, detail }`.

- [ ] **Step 1: Failing tests**

```tsx
it("marks the active step from the stage label", () => {
  render(<AnalysisProgress progress={0.45} stage="Finding chords" />);
  const current = screen.getByRole("listitem", { current: "step" });
  expect(current).toHaveTextContent("Finding chords");
  expect(current).toHaveTextContent("Listening for chords and beats");
});

it("shows an elapsed still-working hint after five seconds", async () => {
  vi.useFakeTimers();
  render(<AnalysisProgress progress={0.45} stage="Finding chords" />);
  act(() => vi.advanceTimersByTime(6000));
  expect(screen.getByText(/still working/i)).toBeInTheDocument();
  expect(screen.getByText(/6s/)).toBeInTheDocument();
});
```

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement** — five steps with pinned labels/details: Getting audio ("Downloading from YouTube…"), Reading audio ("Checking the file and sample rate…"), Finding chords ("Listening for chords and beats…"), Preparing timeline ("Placing chords on the beat grid…"), Ready ("Done"). Map stage by exact string, fallback to step 0 for unknown/missing. Render `<ol>` with `aria-current="step"`; add `<p className="analysis-progress-hint">` with elapsed seconds and "still working" after 5 s in the same stage. Keep the percentage bar and transform test intact. Add CSS for the stepper using tokens only, with a reduced-motion variant that drops the pulse.

- [ ] **Step 4: Verify** — Vitest file, web build, Python suite unaffected.

- [ ] **Step 5: Commit** — `feat: show analysis steps and a live working hint`.

## Self-Review

Spec coverage: step list, details, elapsed hint, truthful bar and reduced motion all have tests. No TBDs; props unchanged.
