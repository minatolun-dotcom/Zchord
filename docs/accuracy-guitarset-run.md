# GuitarSet benchmark run — 2026-11-28

Full three-engine comparison on **360 paired GuitarSet tracks** (CC BY 4.0,
Zenodo record 3371780). GuitarSet was downloaded with
`REA_GUITARSET_DOWNLOAD=1`, SHA-256 verified, and installed in
`data/guitarset/{annotations,audio_mono-mic}` (360 JAMS, 360 WAV, 360 pairs).

BTC used `ZCHORD_BTC_CHECKPOINT=/tmp/opencode/ChordMiniModel/checkpoints/btc_model_large_voca.pt`
(BTC-SL, 12 MB). All engines completed: `legacy=ok nnls_v2=ok btc=ok`.

## Intermediate-view medians (per annotator)

| Metric | legacy | nnls_v2 | btc |
|---|---:|---:|---:|
| root_accuracy | 0.3268 | 0.2661 | 0.3842 |
| major_minor_accuracy | 0.5939 | 0.5048 | 0.6251 |
| transition_recall | 0.8000 | 0.9333 | 0.6667 |
| false_changes_per_minute | 23.92 | 57.76 | 6.75 |
| timestamp_median_ms | 225.7 | 144.7 | 296.8 |
| raw_vocabulary_accuracy | 0.0000 | 0.0000 | 0.0000 |

## Promotion gate

**NOT PROMOTED.** BTC does not beat legacy by ≥2 pp on
`raw_vocabulary_accuracy` (both headline values are 0), and its
`transition_recall` (0.667) is below legacy's (0.800). `legacy` remains the
default engine; BTC stays opt-in via `REA_CHORD_ENGINE=btc`.

## Important caveat about the raw vocabulary number

`raw_vocabulary_accuracy = 0` for all three engines is **not** a real 0%
recognition score. Half of GuitarSet's annotators use extended Harte labels
such as `D#:sus2(7)/1`; our importer preserves the numeric bass degree (`/1`)
verbatim while our predictions have no degree-bass symbols, so those
annotations can never match exactly. The folded metrics above are comparable;
the raw vocabulary figure needs an annotation-normalisation fix before it can
be trusted. Per-metric statuses are `BLOCKED` where any annotator lacks
ground truth, as designed.

The full per-annotator report is `docs/accuracy-v2.md`.
