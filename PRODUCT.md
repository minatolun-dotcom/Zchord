# Product

<!-- impeccable:product-schema 1 -->

<!-- Product facts below are inferred from the approved task brief and design spec;
     no interview was possible in this subagent session. -->

## Platform

web

## Stack

React + TypeScript + Vite in `web/`, with the existing FastAPI + Python backend. The stack was
chosen and approved in `docs/superpowers/specs/2026-11-26-zchord-design.md` before this record.

## Users

Acoustic guitar players who have a song they want to play along with. They know the recording but
not every chord or where it falls, and want a correct, readable chord timeline with guitar
fingerings. The product runs locally first; a public version is planned later.

## Product Purpose

Turn an audio file or a YouTube link into a chord timeline with playable guitar fingerings.
Success means the right chord names at the right times, in an interface calm and quick enough to
use while playing.

## Positioning

Local-first: audio is analyzed by the user's own backend, never sent to a third-party analysis
service. Voicings are generated locally from music theory, not from a proprietary chord
dictionary.

## Operating Context

Used at a desktop or tablet next to the guitar. The workflows are: drop in an audio file, paste a
YouTube link, or find a song via YouTube search; selecting a source opens a dedicated song page
with audio, timeline, and fretboard diagrams. YouTube audio is analyzed only when the user is
authorized to use it, and a rights note appears wherever YouTube controls appear.

## Capabilities and Constraints

- Local-first web app; the same API should be able to serve a public version later.
- Acoustic guitar is the first and active instrument; ukulele, piano, bass, mandolin, and banjo
  are visibly "coming later" rather than silently missing.
- Sources: local audio upload, pasted YouTube URL, and YouTube search results. Choosing a result
  starts analysis and navigates to `/song/:id`.
- Undecided for later: public launch model, quotas/auth, and the exact instrument rollout order.

## Evidence on Hand

The approved design at `docs/superpowers/specs/2026-11-26-zchord-design.md`, a working and tested
FastAPI backend, and a short evaluation corpus of Isophonics annotations. No user research,
testimonials, or commercial claims exist; none may be invented. Accuracy is **blocked, not
measured**: Isophonics supplies annotations but not matching audio, so no accuracy numbers may be
claimed (`docs/accuracy.md`). Authentication, rate limits, and YouTube licensing review are
explicitly deferred to a public release (`README.md`).

## Product Principles

1. Correct chord names and positions beat confident guesses.
2. Analysis stays on the user's machine.
3. The interface must be readable at a glance while playing.
4. Acoustic guitar first; other instruments only when they are real.
5. Be explicit about YouTube rights and about what is still to come.

## Accessibility & Inclusion

Keyboard-operable controls, visible focus, legible contrast, and reduced-motion support are
required in the UI.
