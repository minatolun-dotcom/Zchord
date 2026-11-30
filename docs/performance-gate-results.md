# Reproducible performance gates

Command: `python scripts/gate_performance.py --tracks 9 --step 40 --factors 1,2,4`

Metric definition: per-annotator medians from `evaluate_v2(..., 'intermediate')`.

## Key gate (strict: chroma must be >= NNLS)

| path | median key_accuracy | annotator streams |
|---|---|---|
| NNLS (shipped) | 0.0 | 18 |
| chroma (rejected) | 0.0 | 18 |

Normalized root/quality agreement (chroma vs NNLS): 2/9 vs 3/9.
The `key_accuracy` metric is 0 for both paths on this sample because
predicted sharp labels and Harte ground truth do not share spelling;
the normalized comparison is the one that detected the regression.

## NNLS decimation gate

| factor | raw | transition recall | false changes/min | streams |
|---|---|---|---|---|
| 1 | 0.0 | 0.8461538461538461 | 13.438211105337677 | 18 |
| 2 | 0.0 | 0.8461538461538461 | 13.438211105337677 | 18 |
| 4 | 0.0 | 0.8461538461538461 | 13.438211105337677 | 18 |
