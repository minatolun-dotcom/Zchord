# Batched NNLS solver gate

Command: `python scripts/nnls_solver_gate.py --tracks 9 --step 40 --factor 2`

Verdict: **PASS**

| solver | seconds | raw | recall | false/min | key | normalized key |
|---|---|---|---|---|---|---|
| scipy | 35.29 | 0.0 | 0.8461538461538461 | 13.438211105337677 | 0.0 | 0.3333333333333333 |
| batched | 17.69 | 0.0 | 0.8461538461538461 | 13.438211105337677 | 0.0 | 0.3333333333333333 |
