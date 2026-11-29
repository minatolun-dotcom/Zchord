# Motion performance recording (CDP)

Date: 2026-11-29

A real Chrome DevTools Protocol recording, not a code-only judgement. Headless
Chrome for Testing 159.0.8154.6 was driven over CDP with `Performance.enable`
and `Runtime.evaluate`; the page was the live app at
`http://localhost:5173/song/48d43837b1e1e631a7bec0a9d1d333ca`.

## Continuous playhead transform on the real timeline

A 2.5 s rAF loop wrote `translate3d(...)` to the shipping `.timeline-track`
element — the same property and element the app's own playhead loop writes.

| Measure | Result |
|---|---|
| Frames sampled | 149 |
| Median frame interval | 16.7 ms |
| p95 frame interval | 16.7 ms |
| Frames over 33 ms | 0 |
| Max frame interval | 16.8 ms |
| LayoutCount delta | 0 |
| LayoutDuration delta | 0.0000 s |
| RecalcStyleCount delta | 152 (one inline style write per frame, expected) |
| ScriptDuration delta | 0.0188 s |
| TaskDuration delta | 0.0899 s |

That is 60 fps with no layout work.

## Controlled comparison: `transform` vs `left`

The same scratch element was animated for 1.5 s at ~60 updates/s with each
property, using CDP metric deltas:

| Property | LayoutCount | RecalcStyleCount | LayoutDuration | TaskDuration |
|---|---|---|---|---|
| `transform: translate3d(...)` | 2 | 91 | 0.0006 s | 0.0525 s |
| `left: <x>px` | 90 | 90 | 0.0041 s | 0.0678 s |

The old playhead property produced roughly one layout per frame; the shipping
`transform` version produces none during the animation. This is the measured
cause behind the earlier Block finding.

## Caveat

This is headless Chromium with software rendering on this machine, not a
mid-range phone with a 120 Hz screen. It confirms the mechanical property
choice — zero layout work and 60 fps cadence — but it does not prove frame
rates on physical hardware. The relevant code paths are all compositor-only,
so no main-thread/layout regression is expected there.
