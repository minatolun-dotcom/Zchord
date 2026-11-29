# Chord.ai-Referenced Console Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restructure Zchord's song page into a Chord.ai-inspired practice console: bar-numbered chord grid with Roman numerals, compact status chips, a Basic/Precise chord toggle, one Chord/Capo transpose control, and a bottom voicing/transport panel — plus live YouTube search on typing.

**Architecture:** View-only changes in `web/src`; no engine, schema, stored-analysis or backend changes. Internal `DisplayMode` stays `beginner | intermediate | advanced` for metrics; a new UI-only `ChordComplexity = "basic" | "precise"` maps to `intermediate | advanced`. The existing `simplifySegments`, `Player`, `ChordTimeline`, `FretboardDiagram` and `api.searchYoutube` are reused.

**Tech Stack:** React 19, TypeScript 5, Vite 6, Vitest 3, existing CSS tokens; no new dependency.

**Spec:** `docs/superpowers/specs/2026-11-29-chordai-reference-console-design.md`

## Global Constraints

- No Chord.ai images, icons, fonts, code or exact spacing; information architecture only.
- Engines, stored analyses, correction persistence, local-first behavior, keyboard/screen-reader semantics and dark tokens stay unchanged.
- All new controls are view-time state; they never re-analyse audio or mutate segments.
- Existing control behavior and labels stay except the two explicitly replaced (mode, transpose/capo).
- Verification per task: Vitest, `npm --prefix web run build`, Python suite unaffected.
- TDD: each task writes a failing test first; each task ends with a commit.

## Review Focus

- Enharmonic/spelling and correction round-trip: changing Basic/Precise or transpose must not corrupt stored segments — pinned in Task 3.
- Both transpose tabs must shift displayed pitch by the same semitones — pinned in Task 2.
- Live search must not fire on link-looking input and stale results must not overwrite newer ones — pinned in Task 4.
- Keyboard/screen-reader access to the new tabs, grid cells and picker — pinned in Tasks 1–4.
- Long songs and narrow widths must not clip the grid or bottom panel — pinned in Task 5 captures.

---

### Task 1: Console shell — chips, bar grid, bottom panel

**Files:**
- Modify: `web/src/pages/SongPage.tsx:265-430`
- Modify: `web/src/styles/app.css`
- Modify: `web/src/pages/SongPage.test.tsx`

**Interfaces:**
- Consumes: `displaySegments`, `activeIndex`, `meter`, `bpm`, `romanLabel`, `ChordTimeline`, `Player`
- Produces: `.song-console`, `.status-chips`, `.bar-grid`, `.bar-row`, `.bar-cell`, `.console-bottom` classes.

- [ ] **Step 1: Failing test** — render a ready song; assert `getByRole("group", {name:/chord console/i})`, one `.bar-row` per bar with a visible bar number, the active cell marked `aria-current="step"`, and that the bottom panel contains the player and timeline.
- [ ] **Step 2: Run it to fail.**
- [ ] **Step 3: Implement** — wrap the page body in `.song-console`, move key/meter/BPM into `.status-chips`, replace the `view === "grid"` branch with a bar grid built from beat times/bpm (fallback: one cell per segment when no beat grid), and group voicings/Player/ChordTimeline into `.console-bottom`. Keep the Wave/Grid/Chords switch and all existing controls.
- [ ] **Step 4: Verify** — Vitest file, build, Python suite.
- [ ] **Step 5: Commit** — `feat: restructure the song console around a bar grid`.

### Task 2: One transpose control with Chord and Capo tabs

**Files:**
- Create: `web/src/components/TransposeControl.tsx`, `TransposeControl.test.tsx`
- Modify: `web/src/pages/SongPage.tsx:299-313`, `SongPage.test.tsx`

**Interfaces:**
- Produces: `TransposeControl({ tab, chordShift, capoShift, onTabChange, onChordShiftChange, onCapoShiftChange })`; displayed shift is `chordShift + capoShift`.

- [ ] **Step 1: Failing tests** — clicking Capo tab shows capo value; increasing capo by 1 changes the displayed key label by one semitone; both tabs change the same displayed pitch; no separate transpose row exists.
- [ ] **Step 2: Run them to fail.**
- [ ] **Step 3: Implement** — tabs with `role="tablist"`, ± buttons per tab, `aria-label`s; SongPage keeps `transpose` and `capo` state but renders only this control; all existing uses keep `transpose + capo` as the offset.
- [ ] **Step 4: Verify** — Vitest, build, Python suite.
- [ ] **Step 5: Commit** — `feat: combine transpose and capo into one control`.

### Task 3: Basic/Precise chord complexity

**Files:**
- Create: `web/src/components/ChordComplexity.tsx`, `ChordComplexity.test.tsx`
- Modify: `web/src/pages/SongPage.tsx`, `ModeSwitch.tsx` (keep unchanged for other consumers), `SongPage.test.tsx`, `chordSimplification.test.ts`

**Interfaces:**
- Produces: `type ChordComplexity = "basic" | "precise"`; `mapComplexityToMode(value) -> DisplayMode` ("basic"→intermediate, "precise"→advanced).

- [ ] **Step 1: Failing tests** — only two buttons exist; Basic shows a simplified symbol without slash bass; Precise shows the raw symbol; switching back and forth does not change stored segments.
- [ ] **Step 2: Run them to fail.**
- [ ] **Step 3: Implement** — component with `role="group"` and `aria-pressed`; SongPage holds complexity state, derives `mode` via mapping, removes the three-way ModeSwitch from the console, and updates the "Simplified for …" flag copy to Basic/Precise. Keep `ModeSwitch` exported for other tests/metrics but unused in the console.
- [ ] **Step 4: Verify** — Vitest, build, Python suite.
- [ ] **Step 5: Commit** — `feat: replace three modes with Basic and Precise`.

### Task 4: Live YouTube search while typing

**Files:**
- Modify: `web/src/pages/Landing.tsx`, `Landing.test.tsx`
- Modify: `web/src/components/YouTubePicker.tsx`, `YouTubePicker.test.tsx`

**Interfaces:**
- Produces: `LIVE_SEARCH_DELAY_MS = 400`; landing input opens the picker and updates `pickerQuery` automatically; picker input re-searches debounced; `looksLikeLink` input is excluded.

- [ ] **Step 1: Failing tests** — fake timers: typing "dark" opens picker and calls `api.searchYoutube("dark")` once after 400 ms; rapid typing results in one call; a pasted link makes no search call; Enter still works.
- [ ] **Step 2: Run them to fail.**
- [ ] **Step 3: Implement** — debounced effect in `Landing` on `query` (skip empty/link/pending), reuse `setPickerQuery` + `setPickerOpen(true)`; debounced effect in `YouTubePicker` on its own query after mount; keep existing `requestId` guard and submit handler.
- [ ] **Step 4: Verify** — Vitest, build, Python suite.
- [ ] **Step 5: Commit** — `feat: search YouTube automatically while typing`.

### Task 5: Visual verification and finish

**Files:**
- `.impeccable/review/desktop.png`, `mobile.png` (working material, gitignored)
- `docs/superpowers/specs/2026-11-29-chordai-reference-console-design.md` (direction contract additions)

- [ ] **Step 1:** Add the direction contract (THESIS / OWN-WORLD / STORY / FIRST VIEWPORT / FORM / FINISH) to the brief.
- [ ] **Step 2:** Run `impeccable first-viewport` on the song route at desktop and mobile, open both captures, fix material gaps in one batch.
- [ ] **Step 3:** Run `impeccable detect --json` on changed web files; fix mechanical findings.
- [ ] **Step 4:** Dispatch the shipped finish reviewer with the brief, captures and detector output; act on its disposition.
- [ ] **Step 5:** Record the verdict in the brief and commit the final state.

## Self-Review

Spec coverage: layout, chips, bar grid, Basic/Precise, unified transpose/capo and live search each have a task; boundaries are pinned by tests and unchanged by design. No TBDs; types are consistent across tasks.
