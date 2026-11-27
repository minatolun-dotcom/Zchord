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

## Evaluation data and audio — GuitarSet 1.1.0 (primary v2 benchmark)

- Publisher: Music and Audio Research Lab (NYU) and C4DM (Queen Mary); Zenodo
  record <https://zenodo.org/records/3371780>, DOI `10.5281/zenodo.3371780`,
  first-party repository <https://github.com/marl/GuitarSet>.
- Rights/license: **CC BY 4.0 for both annotations and audio** (verified from the
  Zenodo record's `license.id: cc-by-4.0`). Repository code is MIT. Attribution
  is recorded here; the archives are downloaded locally and are not bundled in
  app releases.
- Citation: Xi, Bittner, Pauwels, Ye & Bello, "GuitarSet: A Dataset for Guitar
  Transcription", ISMIR 2018. Dataset version 1.1.0 adds global key annotation
  to every JAMS file; only global key ground truth is scored by the benchmark.
- Files used: `annotation.zip` (39,132,574 bytes, 360 JAMS files) and
  `audio_mono-mic.zip` (656,927,981 bytes, 360 `_mic.wav` recordings). Zenodo
  publishes MD5 for these archives (`b39b78e63d3446f2e54ddb7a54df9b10` and
  `275966d6610ac34999b58426beb119c3` respectively).
- Pinned SHA-256 (enforced by `server/benchmark_v2.ensure_guitarset()` before
  extraction; also the single source of truth for `scripts/setup.sh`):
  - `annotation.zip`: `8daa02e6417ccca1685feb44b135e95928ad7037e5032ecb326b5791856fda99`
    (computed locally from the downloaded Zenodo archive on 2026-11-26).
  - `audio_mono-mic.zip`: `237cdc58353d25c3c9683f4565a0f1cf2db30a9051abca545a919f8f1296dc28`
    (from a published `SHA256SUMS` for byte-identical copies of the same two
    Zenodo files, cross-checked against Zenodo's MD5 and the mirror's Git LFS
    SHA-256 object ids; NOT independently recomputed here because the 626 MB
    transfer could not complete in this environment).
- Installation is opt-in: `REA_GUITARSET_DOWNLOAD=1 scripts/setup.sh`, or
  `python -m server.benchmark_v2` with `REA_GUITARSET_DOWNLOAD=1`. If download or
  verification fails, `docs/accuracy-v2.md` records `blocked`; no accuracy value
  is invented. Known annotation errata are listed on the Zenodo record.
- Mismatch remediation / verified override: `ensure_guitarset()` NEVER deletes a
  failed download. It keeps the archive at `data/guitarset/<archive>.zip` and
  reports expected/actual digests. Because the audio digest was not recomputed
  locally, an operator who verifies the Zenodo bytes may set
  `REA_GUITARSET_AUDIO_SHA256=<64-hex digest>` (for example from
  `sha256sum data/guitarset/audio_mono-mic.zip`) to replace only that pin; the
  annotation pin and all other verification remain enforced. A wrong override
  keeps the archive too, so no large download is lost to an unverifiable pin.
  A partial installation (fewer than the 360 paired tracks in the release) is
  never accepted as complete.
- Isophonics remains separate, license-unresolved and legacy-only; the section
  above and `tests/test_benchmark.py` are unchanged.

## Runtime dependencies (not bundled into releases)

Versions are pinned by `requirements.txt`, `package.json` and `web/package.json`;
full license texts ship with each installed distribution (check the installed
`*.dist-info` / `node_modules/<pkg>/LICENSE` before redistribution).

- Python: FastAPI (MIT), uvicorn (BSD-3-Clause), python-multipart (Apache-2.0),
  NumPy and SciPy (BSD-3-Clause), librosa (ISC), soundfile (BSD-3-Clause; it links
  libsndfile, LGPL-2.1+), yt-dlp (Unlicense), Pydantic (MIT), pytest (MIT),
  httpx (BSD-3-Clause), PyTorch (MIT, CPU wheel).
- PyTorch (local offline inference, Task 1): pinned `torch==2.15.0`, the CPU wheel
  installed from the PyTorch CPU index (`https://download.pytorch.org/whl/cpu`);
  the shared project venv `/home/popsickle/project/Zchord/.venv` already carried
  `torch 2.15.0+cpu`, so no reinstall was needed. License: MIT.
- madmom: probed with the shared project venv (`import madmom`); the package is not
  installed there and the probe failed, so `madmom==0.16.1` was NOT added to
  `requirements.txt`. The numpy 2.5 / madmom compatibility question therefore
  remains unverified; beat tracking stays on the existing `server.align.beat_grid`
  (librosa-based) path. Revisit only after a verified madmom + numpy 2.5 install.
- Frontend: React and React DOM (MIT), React Router (MIT), Vite (MIT), TypeScript
  (Apache-2.0), Vitest and Testing Library (MIT).
- External tools invoked by subprocess, never bundled: `ffmpeg`/`ffprobe` (LGPL-2.1+
  or GPL depending on the build — respect the build you install) and `yt-dlp`.

## Recognition model

`server/recognizer.py` computes its chord templates from the note sets in
`server/theory.py` at import time, so no third-party model license applies to the
recognizer itself. No model weights are bundled with this repository: `data/` is
gitignored and no checkpoint is committed.

The opt-in `nnls_v2` engine is in-house code: it uses librosa (ISC) primitives
plus our own NNLS chroma, key estimation, decoding and segmentation, and ships no
bundled weights, checkpoints or vendor models. It is registered in
`server/engine.py` but the **default remains `legacy`**: the Phase-7 accuracy gate
is blocked/not evaluable in this checkout and a default switch requires separate
explicit approval (see `docs/accuracy-v2-decision.md`). The benchmark's GuitarSet archives
are CC BY 4.0, downloaded locally and never bundled; no new third-party asset is
introduced by v2.

The opt-in `btc` engine uses inference helpers ported from the MIT-licensed
ChordMiniModel project (<https://github.com/ptnghia-j/ChordMiniModel>, MIT License,
`Copyright (c) 2026 ChordMini contributors`) into `server/btc_inference.py`; the
source mapping and adaptations are recorded in that module's docstring. Its
BTC-SL checkpoint `btc_model_large_voca.pt` (170-class vocabulary) is an upstream
artifact selected by the operator through `ZCHORD_BTC_CHECKPOINT`, defaulting to
`data/models/btc_model_large_voca.pt`. The local verification copy was held
outside the worktree under `/tmp/opencode/ChordMiniModel/checkpoints/` and is not
committed; redistributing the weight bytes requires confirming the upstream
license covers that artifact. `comparison_factories()` adds `btc` to the A/B run
only when that checkpoint path exists, and never because `REA_CHORD_ENGINE` is set.

Accuracy claims are GuitarSet-only (CC BY 4.0). No Chordify site content is
scraped or committed, and CASD annotations without paired audio are not scored.
The promotion gate requires `raw_vocabulary_accuracy >= legacy + 0.02` and
`transition_recall >= legacy - 0.01` on GuitarSet; the current run is `blocked`
(no GuitarSet audio installed locally) and therefore reports `NOT PROMOTED`, with
`legacy` still the default engine and BTC remaining opt-in.

## YouTube content and thumbnails

YouTube is a service, not a data dependency bundled with the app. Downloading audio
and displaying search thumbnails may be subject to YouTube's terms; the app requires
the user to initiate each request and displays a rights notice wherever YouTube
controls appear. See the public-release TODOs in `README.md`.
