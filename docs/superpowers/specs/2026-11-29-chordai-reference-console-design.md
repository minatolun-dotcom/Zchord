# Chord.ai-referenced song console — design brief

Date: 2026-11-29
Status: draft for confirmation (shape output; no code yet)

## Job and audience

A guitar player opens a song on a desktop/tablet next to the instrument and wants to know the chord now and the chord coming up, without hunting. Operate surface: the interface is a practice tool, not a showcase.

## Outcome and proof

Success is seeing the active chord, its bar position and the next bar at a glance while playing, then reaching the fingering or transport control without leaving the view. Proof is the existing real analysis data: segments, beats, meter, key and voicings already in `AnalysisResult`. No new accuracy claim is made.

## Selected direction

Use Chord.ai's console as an *information-architecture* reference, not as an asset source: a bar-numbered grid of chord/Roman-numeral cells filling the main stage, compact status chips for key, meter and tempo, one transpose control whose two tabs are Chord and Capo, and a bottom panel that keeps Basic/Precise, voicing cards and transport in one dense strip. Adapt it for a wide screen: the grid stays readable at a distance, the active cell and the next bar carry the amber signal, and the Wave/Grid/Chords mode switch remains as a view control.

## Scope and boundaries

- Change: song-page layout, bar/beat grid presentation, status chip strip, bottom voicing/transport panel, the chord-complexity control and the transpose/capo control, plus the CSS that supports them.
- Unchanged: engines, stored analyses, recognition data, local-first behaviour, keyboard/screen-reader semantics, and the existing dark palette/tokens. Existing controls keep their behaviour and labels except the two controls explicitly replaced below.
- Anti-goals: copying Chord.ai images, icons, fonts, code or exact spacing; a phone-shaped clone; adding cloud features.

## States and ranges

Songs range from a few bars to several hundred; the grid must scroll horizontally without losing the playhead. Empty, loading, failed and unanalysed states keep their current copy and behaviour. The three display modes collapse to two: **Basic** shows the nine-quality simplified symbol with no slash bass; **Precise** shows the full stored symbol including extensions, slash bass and inversions. Basic maps to today's `intermediate` fold, Precise to today's `advanced` passthrough; the old beginner-only fold is no longer offered as a separate choice.

## Interaction and layout

Top: compact chips (key · meter · BPM) plus the existing view switch. Beside them, **one** transpose control with two tabs — **Chord** and **Capo** — replacing the separate transpose and capo rows. Both tabs shift the displayed key and chord names by the same number of semitones; there is no hidden offset between them and no separate transpose control. Middle: bar-numbered grid with one cell per beat, chord symbol and optional Roman numeral, active cell highlighted, next bar lightly tinted; corrections still open the existing picker. Bottom: Basic/Precise toggle, voicing cards beside the transport strip (speed, loop, scrub, prev/play/next), always visible while the grid scrolls.

Landing search: typing a song name automatically searches YouTube after a short debounce, opening/updating the result picker without pressing Enter. Pasting a link still analyses on submit; link-looking text never fires repeated live searches. The picker's own input uses the same debounced live search. Request sequencing already in `YouTubePicker` prevents stale results.

## Constraints and open decisions

React 19 + TypeScript + Vite, existing tokens in `web/src/styles/tokens.css`, Vitest component tests, no new dependency. Open: whether Roman numerals show by default (evidence: `romanNumerals.ts` already falls back safely) and whether the bottom panel is collapsible at narrow widths. Both new controls must keep their values in view-time state only; they never re-analyse audio or mutate stored segments. Neither changes data or accessibility.

## Direction contract

THESIS: The song page is a practice console whose bar grid makes the current and next chord legible at a glance; it refuses the generic dashboard of separate transpose/capo rows and a three-way complexity menu.

OWN-WORLD: Deep navy ground, raised slate panels, one amber signal for the active beat and primary action; Inter for controls, IBM Plex Mono for chord data; tabular numerals and 12–16px radii; dense but calm, with no decorative gradients or glass.

STORY: The player sees the bar they are in, the chord they are playing and the bar coming next; Basic/Precise is one switch for how much detail to show; Chord/Capo are two tabs of one pitch control. Everything stays in view while playing.

FIRST VIEWPORT: A compact status row, one transpose control with Chord/Capo tabs, then a horizontally scrolling bar-numbered grid with the active cell in amber and the next bar lightly tinted; below it a bottom strip with Basic/Precise, voicing cards, transport and the chord timeline.

FORM: Operate surface, code-led. `seed: none (pinned)` — "i want the ui of chorai.net as our reference" with Basic/Precise and a single Chord/Capo transpose control.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance.

## Finish verdict

The shipped finish reviewer returned **ship**, scoped to the five findings from its earlier `fix` disposition: all five were scored resolved against the recaptured desktop and mobile screenshots (pitch readout, enharmonic key label, next-bar tint, bottom-strip voicing/complexity, picker link guard). Detector on changed web files: `[]`. Verification: 181 Vitest tests, web build, 564 Python tests. No approved comp; code-led Operate surface. This verdict does not claim whole-surface review beyond those five fixes.
