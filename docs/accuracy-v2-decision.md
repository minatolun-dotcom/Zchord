# Phase-7 decision — legacy vs nnls_v2

Date: 2026-11-27 (manual sign-off)
Status: **NOT EVALUABLE — the gate was neither passed nor failed.**

This is the durable, hand-maintained decision record. The generated tables in
[`accuracy-v2.md`](accuracy-v2.md) are rewritten in full by
`python -m server.benchmark_v2`; this file is deliberately independent of that
generator so the decision survives a future benchmark run.

**Gate:** v2 may become the default only if it improves the per-annotator
**median** on GuitarSet without regressing any annotator beyond the agreed
tolerance (spec resolved decision 14). The median and spread come from
per-annotator values, never from one collapsed "truth".

**Outcome: NOT EVALUABLE.** No paired, checksum-verified GuitarSet audio and
annotations exist in this checkout; every metric in `accuracy-v2.md` is
`BLOCKED` (0 tracks). With no per-annotator values there is no median to
compare, no baseline to improve on and no annotator delta to test against the
tolerance. The synthetic fixture tests verify that the metric code runs; they
are not accuracy measurements and were not used to infer a verdict.

**Default engine: `legacy`.** `nnls_v2` is implemented and registered in the
production factory (`server/engine.py`); `REA_CHORD_ENGINE=nnls_v2` selects it
for new analyses and is covered by a factory test. This opt-in neither changes
the default nor implies approval to change it.

**Approval:** switching the default to `nnls_v2` requires a separate, explicit
decision after the gate has actually been evaluated. Passing the gate later
would not by itself flip the default.

**Also blocked / not scored:** global key accuracy needs GuitarSet key ground
truth; chord-change and borrowed-key ground truth is not established by these
datasets, so those metrics remain `BLOCKED`; inversion is scored only where
bass/slash annotations exist. The five-excerpt, 1440×900, no-scroll DOM
usability check was not run here (no dataset). The component test
`web/src/components/ChordTimeline.test.tsx` verifies bold chord labels, a
minimum block width, the active beat cell and playhead placement, but is not a
substitute for that check.

**To unblock:** run `REA_GUITARSET_DOWNLOAD=1 python -m server.benchmark_v2`
with network access, verify both SHA-256 pins, regenerate the tables in
`accuracy-v2.md`, then evaluate the median/no-regression gate and record
explicit approval **in this file** before changing the default engine.
