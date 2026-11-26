# Third-party notices

## Evaluation data — Isophonics / The Beatles chord annotations

- Publisher: Centre for Digital Music (C4DM), Queen Mary University of London.
- Annotation documentation: <https://isophonics.net/content/reference-annotations.html>
- Dataset index: <https://isophonics.net/datasets.html>
- Archive URL: <https://isophonics.net/files/annotations/The%20Beatles%20Annotations.tar.gz>
- Recorded SHA-256: `e642f7f999c1df791326358050ce6cbb99684137c1d9cdd3e89dae6e87c81fdc`
  (constant in `scripts/setup.sh`; the 2.8 MB annotation-only archive was fetched and
  hashed on 2026-11-26, and the HTTPS URL answered HTTP 200).
- Contents: Harte/MIREX-style `.lab` chord annotations (180 files under `chordlab/`;
  the archive also holds key/segment/beat annotations that setup does not install).
  No audio is included; the original CD issues must be supplied by the user for
  accuracy runs.
- Rights/license: no explicit open license is published for these chord annotations;
  the mirdata dataset record notes "we couldn't find the license information for the
  Beatles dataset". They are supplied for research use with attribution to
  C4DM/Isophonics, and redistribution rights are unverified. The project's
  permissive-license requirement applies to pretrained models, not evaluation data,
  but attribution is recorded here. Do not bundle the annotations in app releases.
- Citation: Mauch, Cannam, Davies, Dixon, Harte, Kolozali, Tidhar & Sandler,
  "OMRAS2 metadata project 2009", ISMIR 2009; chord label syntax from Chris Harte's
  2010 PhD thesis.
- Installed locally by `scripts/setup.sh` into `data/benchmark/annotations/`; this
  directory is gitignored and is absent until a successful download.
