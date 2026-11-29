# APPROXIMATE BASELINE — Chord.ai TFLite (research only)

> Not a Zchord accuracy claim. The app's native postprocessing thresholds
> were not recovered; window stitching and smoothing here are our own.
> Predictions are matched to annotations by time, but each 0.128 s step
> is scored once; this is still an approximate baseline.
> Model files are external and are never committed or shipped.

Tracks scored: 720

| fold | mean accuracy | median accuracy |
|---|---|---|
| raw | 0.06503580826015143 | 0.0 |
| simple9 | 0.09132905010259056 | 0.0051813471502590676 |

Per-annotator simple9 medians:

- annotator-15: 0.0077 (360 tracks)
- annotator-16: 0.0000 (360 tracks)
