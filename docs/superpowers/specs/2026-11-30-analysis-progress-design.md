# Analysis progress stepper — short design

Date: 2026-11-30
Status: draft for approval

## Intent

A song analysis jumps from 10% to 45% and then stays at "Finding chords" for
tens of seconds. Users read that as a hang. Show *where* the job is with a
stable step list, a plain-language detail for the active step, and an elapsed
"still working" hint. No backend or data change.

## Goals

- Five evenly spaced steps: Getting audio → Reading audio → Finding chords →
  Preparing timeline → Ready, with the active step highlighted.
- One short detail line per step, e.g. "Listening for chords and beats…".
- A live elapsed counter (seconds) and a gentle "still working" line after 5 s
  in one stage, so long stages read as activity rather than a freeze.
- The existing percentage bar stays truthful to `meta.progress`; its transform
  transition is unchanged.

## Boundaries

- Frontend only: `AnalysisProgress.tsx`, `app.css`, tests.
- No invented percentage, no engine/stage changes, no new dependency.
- Keyboard/screen-reader semantics preserved (`role="status"`, `aria-live`).
- Dark tokens and one amber accent unchanged.

## Approach

`AnalysisProgress` maps the incoming `stage` string to a step index; unknown
stages keep the first step rather than fabricating a label. A `useEffect`
interval updates an elapsed-seconds state only while the component is mounted;
reduced motion keeps the same text without pulsing. The stepper is a `<ol>`
with `aria-current="step"` on the active item.

## Left to the plan

Exact copy strings and the 5 s threshold are pinned above; test cases and CSS
class names are builder decisions.
