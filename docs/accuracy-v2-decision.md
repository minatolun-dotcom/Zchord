# Phase-7 decision — legacy vs candidates

Date: 2026-11-29 (manual sign-off, after the 360-track GuitarSet run)
Status: **EVALUATED — gate NOT PROMOTED.**

This is the durable, hand-maintained decision record. The generated tables in
[`accuracy-v2.md`](accuracy-v2.md) are rewritten in full by
`python -m server.benchmark_v2`; this file is deliberately independent of that
generator so the decision survives a future benchmark run.

## Gate

A candidate may replace `legacy` only when all four conditions hold on the
per-annotator **medians** of the required `intermediate` view on GuitarSet:

- `raw_vocabulary_accuracy >= legacy + 0.02`
- `transition_recall >= legacy - 0.01`
- `false_changes_per_minute <= legacy`
- `timestamp_median_ms <= legacy`

Missing, blocked or non-numeric metrics never count as zero or as promotion.
The medians and spread come from per-annotator values, never from one collapsed
"truth". The original Phase-7 "no annotator regressing beyond the agreed
tolerance" clause has no quantified tolerance in the spec, so it remains
unevaluated; the four numeric conditions above are the applied gate.

## Evidence and outcome

The paired, checked GuitarSet installation is present (360 audio/annotation
pairs), so the previous `NOT EVALUABLE` status is stale. The 2026-11-29 run
reports `legacy=ok nnls_v2=ok`; BTC and hybrid are excluded because no ChordMini
checkpoint file is present. `intermediate` medians:

| metric | legacy | nnls_v2 |
|---|---|---|
| root_accuracy | 0.3268 | 0.2692 |
| raw_vocabulary_accuracy | 0.0431 | 0.0000 |
| transition_recall | 0.8000 | 0.9231 |
| false_changes_per_minute | 23.9170 | 52.0703 |
| timestamp_median_ms | 225.6981 | 156.3387 |

The v2 row uses `plp` beat tracking (`engine_version=2.1`): recall and
timestamp error improved over the earlier `beat_track` run, but false changes
per minute rose sharply. Raw accuracy is still zero, so the gate fails.

**Outcome: NOT PROMOTED.** `nnls_v2` does not clear the raw-accuracy gain or the
false-change non-regression condition. No candidate is available for BTC/hybrid
in this checkout.

Beat tracking was evaluated separately on the same 360 tracks at ±70 ms:
median F1 `track=0.4215`, `plp=0.5602`; the production constant in
`server/beats.py` is therefore `plp`. The research-only TFLite baseline path is
documented in [`accuracy-chordai-baseline.md`](accuracy-chordai-baseline.md)
and is explicitly approximate; it is not an accuracy claim.

## Default engine

`legacy` remains the default. `nnls_v2`, `btc` and `hybrid` stay opt-in via
`REA_CHORD_ENGINE`; stored analyses keep their own engine identity and are never
silently re-analysed.

## Approval

Switching the default requires a separate, explicit decision recorded here
after a gate has actually passed. Passing the gate later would not by itself
flip the default.

## Still blocked / not scored

- Isophonics has annotations but no paired local audio; it stays blocked and
  is not a headline comparison.
- CASD has no paired audio and is non-commercial; it is out of scope.
- Inversion accuracy is scored only where slash/bass annotations exist;
  chord-change and borrowed-key ground truth is not established by the
  datasets, so those remain blocked. Global `key_accuracy` is scored and is
  0.0000 for legacy on this corpus.
- The five-excerpt, 1440×900, no-scroll DOM usability check was not run here;
  component tests are not a substitute.
