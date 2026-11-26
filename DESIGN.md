---
name: Zchord
description: A calm workbench for music — chord timelines and guitar fingerings, local-first.
colors:
  paper: "#f7f3ec"
  paper-raised: "#fffdf8"
  paper-sunken: "#efe9de"
  ink: "#211d18"
  ink-soft: "#5d5549"
  accent: "#b14f28"
  accent-soft: "#f2e2d5"
  on-accent: "#fffaf4"
  line: "#dcd2c4"
typography:
  display:
    fontFamily: "Iowan Old Style, Palatino Linotype, Georgia, serif"
    fontSize: "3.25rem"
    fontWeight: 400
    lineHeight: 1.05
    letterSpacing: "-0.02em"
  body:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif"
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
  sm: "4px"
  md: "10px"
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
    rounded: "{rounded.sm}"
    padding: "14px 22px"
  button-quiet:
    backgroundColor: "{colors.paper-raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "14px 22px"
  card:
    backgroundColor: "{colors.paper-raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "32px"
  input:
    backgroundColor: "{colors.paper-raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "14px 16px"
---

# Design System: Zchord

## Overview

The world is a **workbench for music**: warm paper, deep ink, one copper accent, and the quiet
precision of a luthier's bench. It is an Operate surface — the visitor is here to get a job done,
so hierarchy and legibility outrank expression. Character lives in the details: a monospace
column of timings, real fretboard drawings, generous margins, and small, deliberate motion.
No gray boxes, no generic dashboard chrome, no gradient buttons.

## Colors

Warm off-white surfaces (`paper`, `paper-raised`) sit above a slightly sunken `paper-sunken` for
insets and the page ground. `ink` carries headings and chord symbols; `ink-soft` carries supporting
copy and metadata. `accent` (copper) is the *only* chromatic accent: it marks the active control,
the playhead, and the one primary action. `accent-soft` is its wash for selected states. `line` is
a warm hairline, never a gray border. Text on paper always clears 4.5:1; white-on-copper is used
only for the primary button.

## Typography

A serif display face sets the one hero line, like the title page of a songbook. Body copy is a
neutral system sans. **Monospace is reserved for timings, chord symbols, ids, and counts** — never
for headings or sentences. Spacing between label and value is generous; numbers line up on their
digits.

## Layout

A centered, max-width workbench column with a narrow header. The landing opens with the hero and
then two source panels side by side (file and YouTube), each with its own quiet instruction and
one clear action. At tablet width the panels stack; at phone width the hero scales down and the
panels become full-width. Content never touches the edges of the viewport.

## Elevation & Depth

Declare depth once: cards use a 1px `line` hairline and no shadow. The one floating popover uses a
soft, warm-tinted shadow instead of a border. There is no full-screen scrim; dismissal is a quiet
click-away or Escape.

## Shapes

Corners are small and honest: 4px on inputs and buttons, 10px on chips and small surfaces, and
16px on the large source cards (the `rounded.lg` token). Fretboard diagrams are drawn as real SVG —
nut, inlays, strings, frets, and finger dots — with the same ink/accent vocabulary as the rest of
the app.

**Imagery carve-out:** the app fetches no external fonts or imagery on load. The one exception is
the YouTube search picker's thumbnails: they are requested only after the user opens the picker,
are opt-in, and are never used for uploaded audio or on page load. The rest of the tool remains
fully usable offline; a blocked image request degrades to a drawn placeholder, not a broken view.

## Components

- **Source card** — a warm paper panel with a clear heading, one supporting sentence, and a
  single primary action at the bottom. The heading carries the weight; no eyebrow labels.
- **Primary button** — copper with off-white text; hover deepens slightly and lifts 1px; focus
  shows a warm ring. Quiet buttons are paper with an ink hairline.
- **Text input** — paper raised, ink hairline, mono only when the value is an id/link/timing;
  focus uses the accent ring.
- **Result row** — thumbnail, title, channel, and duration in mono; full row is clickable and
  keyboard operable.
- **Rights notice** — small ink-soft text with a hairline divider, always adjacent to YouTube
  controls; it is information, not a warning banner.
- **Fretboard SVG** — ink strings/frets, accent finger dots, mono chord label.

## Do's and Don'ts

- Do keep the one accent scarce: one primary action per view, plus the active/playhead state.
- Do use space to separate ideas, and mono for anything that is a number or chord symbol.
- Do animate only small things (hover lift, popup entrance, playhead) and honor reduced motion.
- Don't use gray fills, generic card grids, emoji icons, or multiple accent hues.
- Don't fetch external fonts or imagery on load; the only external images are the opt-in
  YouTube picker thumbnails described in Shapes.
- Don't invent usage claims, testimonials, or "AI magic" copy.
