---
name: Zchord
description: A dark practice console — chord timelines, real waveform and guitar fingerings, local-first.
colors:
  paper: "#0c1522"
  paper-raised: "#152238"
  paper-sunken: "#09111c"
  ink: "#f2f6fb"
  ink-soft: "#a8b8cc"
  accent: "#f1c453"
  accent-soft: "#3a321d"
  on-accent: "#161b12"
  line: "#2a3b52"
typography:
  display:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.05rem"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "0em"
  body:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: "0em"
  mono:
    fontFamily: "IBM Plex Mono, SFMono-Regular, Menlo, Consolas, monospace"
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: 1.5
    letterSpacing: "0.01em"
rounded:
  sm: "7px"
  md: "12px"
  lg: "16px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "40px"
  2xl: "64px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    rounded: "999px"
    padding: "11px 24px"
  button-quiet:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "999px"
    padding: "12px 22px"
  card:
    backgroundColor: "{colors.paper-raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "16px"
  input:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "999px"
    padding: "12px 0"
---

# Design System: Zchord

## Overview

The world is a **practice console at night**: deep navy ground, raised slate panels, one amber
signal for the playhead, active chord and primary action. It is an Operate surface — the visitor
is here to find the chords of a song and play along, so scanability and timing legibility outrank
expression. The reference for craft is the Chord.ai app's density and calm; no Chord.ai images,
icons or code are used.

## Colors

`paper` is the dark ground, `paper-raised` lifts panels, `paper-sunken` recedes into insets.
`ink` carries titles and chord symbols, `ink-soft` carries metadata. The single amber `accent`
marks the playhead, the active chord block, the active view tab and the one primary action.
`accent-soft` is its wash; `on-accent` is dark ink on amber. `line` is a cool hairline. All body
and placeholder pairs clear 4.5:1.

## Typography

One system sans carries the whole interface — no display serif, no kicker labels. Chord symbols,
timings, frets and counts use the mono face with tabular numerals. Song titles are short, single
line and ellipsized rather than wrapped.

## Landing

A large centred `zchord` title sits above one compact search field. That field holds icon-only
upload and find buttons on either side of the input: upload accepts click or drag-and-drop, find
either starts a pasted link or opens the result picker. No header, hero copy, specimen diagrams or
explanatory panels. A single muted rights line is the only supporting text. Hovering the field and
its buttons gives a small, immediate lift.

## Song console

A top bar holds a back control, the song title with source and duration, and a segmented view
switch (Wave / Grid / Chords). Below it a compact status row shows the key, meter and tempo, and a
single pitch control offers Chord and Capo tabs; both tabs shift the displayed key and chord names
by the same number of semitones. The default Grid stage is a bar-numbered grid of beat cells with
chord symbols, the active beat in amber and the following bar lightly tinted. Wave and Chords keep
the waveform and large fretboard behind the same view switch; changing views fades and lifts the
stage in. The bottom strip keeps Basic/Precise chord complexity, the current chord's fingering,
the instrument switcher, a custom transport (back/forward, play/pause, progress, speed, loop) and
the chord ruler; clicking a ruler block opens the correction picker.

## Motion

One authored moment: the stage transition when the view changes. Supporting motion is fast and
functional — playhead tracking, active-chord lift, tab and button feedback, picker entrance.
Every animation has a reduced-motion alternative that keeps state changes legible.

## Shapes & depth

Inputs and buttons use small radii; panels use 12–16px. Depth is a single 1px hairline plus one
bounded soft shadow on the search field and picker. No gradient text, no decorative glass, no
hard offset shadows. Fretboards are real SVG geometry with the same ink/accent vocabulary.

## Imagery carve-out

The app fetches no external fonts or imagery on load. The one exception is the YouTube picker's
thumbnails: requested only after the user opens the picker, opt-in, and never used for uploaded
audio. The rest works offline; a blocked image degrades to a placeholder.
