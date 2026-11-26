# GuitarSet split manifests

These files are committed metadata for the chord-engine v2 benchmark and
parameter fitting. Splits are files, not hints: every later fit or tuning run
that uses these manifests must honour the held-out test split.

Dataset: GuitarSet v1.1.0, CC BY 4.0 (annotations and audio), Zenodo record
`https://zenodo.org/records/3371780`. See `THIRD_PARTY_NOTICES.md` for the
citation, archive pins and licence notes. No audio or model weights are stored
here.

## Files and format

`train.json`, `validation.json` and `test.json` each contain one JSON object:

```json
{
  "dataset": "guitarset",
  "split": "train",
  "version": 1,
  "tracks": [
    {"track_id": "00_BN1-129-Eb_comp", "sha256": "<64 lowercase hex characters>"}
  ]
}
```

* `track_id` is the GuitarSet JAMS stem (the same id the importer derives from
  the file name, e.g. `03_SS1-100-C#_comp`). The paired mono-mic WAV carries a
  `_mic` suffix and is not part of the identity.
* `sha256` is the SHA-256 of the **JAMS annotation file bytes** in
  `annotation.zip`, recorded as provenance for that track. The file itself is
  not bundled; GuitarSet is downloaded and verified separately by
  `server.benchmark_v2.ensure_guitarset()`.
* `version` pins the manifest schema. `server.splits.load_splits()` refuses a
  different dataset, version, missing/duplicate track, malformed digest, wrong
  split label, or a track whose id appears in more than one file.

Counts (360 paired tracks total): 247 train, 32 validation, 81 test.

## Assignment rule

`server.splits.split_for_track(track_id)` computes
`sha256("guitarset/<track_id>")`, takes the first eight hex digits as a base-16
integer modulo 100, then assigns: 0-69 to train, 70-79 to validation and 80-99
to test. The rule needs no dataset download, is stable across runs, and lets
`load_splits()` detect any edited track id or split assignment. Digests are
provenance: verifying them against file bytes requires the installed dataset;
`load_splits()` only checks that each digest is well-formed.

## Regeneration

The committed hashes were computed from the pinned `annotation.zip` bytes. To
regenerate after a verified new download, compute each JAMS file's SHA-256,
group the `(track_id, sha256)` pairs with `split_for_track`, write one sorted
`tracks` list per split with the fields above, and re-run the split tests. Never
reassign a track by hand to improve a benchmark number: that is tuning on the
test split.

## Enforcement

`server.learning.fit_parameters(train_records, base)` checks every record's
track id against these files *before* computing any statistic. Test tracks are
refused with a `ValueError` naming the test split; validation and unknown
tracks are refused too, so fitting uses train records only. The fitted artifact
(`FittedParameters`) contains the knob set, three fitted values and a fingerprint
(SHA-256 of the canonical knob set plus fitted values); it contains no neural
weights, no LLM labels and no test-split evidence.
