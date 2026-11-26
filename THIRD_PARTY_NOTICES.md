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

## Runtime dependencies (not bundled into releases)

Versions are pinned by `requirements.txt`, `package.json` and `web/package.json`;
full license texts ship with each installed distribution (check the installed
`*.dist-info` / `node_modules/<pkg>/LICENSE` before redistribution).

- Python: FastAPI (MIT), uvicorn (BSD-3-Clause), python-multipart (Apache-2.0),
  NumPy and SciPy (BSD-3-Clause), librosa (ISC), soundfile (BSD-3-Clause; it links
  libsndfile, LGPL-2.1+), yt-dlp (Unlicense), Pydantic (MIT), pytest (MIT),
  httpx (BSD-3-Clause).
- Frontend: React and React DOM (MIT), React Router (MIT), Vite (MIT), TypeScript
  (Apache-2.0), Vitest and Testing Library (MIT).
- External tools invoked by subprocess, never bundled: `ffmpeg`/`ffprobe` (LGPL-2.1+
  or GPL depending on the build — respect the build you install) and `yt-dlp`.

## Recognition model

There are no pretrained model weights, vendor chord dictionaries, or downloaded
models in this project. `server/recognizer.py` computes its chord templates from
the note sets in `server/theory.py` at import time, so no third-party model license
applies to the recognizer itself.

## YouTube content and thumbnails

YouTube is a service, not a data dependency bundled with the app. Downloading audio
and displaying search thumbnails may be subject to YouTube's terms; the app requires
the user to initiate each request and displays a rights notice wherever YouTube
controls appear. See the public-release TODOs in `README.md`.
