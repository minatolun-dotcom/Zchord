# Zchord

[![CI](https://github.com/minatolun-dotcom/Zchord/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/minatolun-dotcom/Zchord/actions/workflows/ci.yml)

Local-first chord recognition web app. Drop in an audio file or a YouTube link and get
a chord timeline with guitar fingerings. Audio is analyzed by the backend on your own
machine — nothing is uploaded to a third-party analysis service.

## Requirements

- Python 3.14 (the version this release was verified with; setup works with any
  compatible Python 3 that can build the pinned wheels),
- Node 26 / npm 12 (the versions verified here; setup uses the versions on `PATH`),
- ffmpeg and ffprobe on `PATH` (verified with ffmpeg n9.1),
- `yt-dlp` for YouTube ingest (installed into `.venv` by setup),
- network access once, to install dependencies and optionally download the
  benchmark annotations.

If setup installs command-line tools under `~/.local/bin` (for example with
`pip install --user`), make sure that directory is on your `PATH` before running
setup or `npm run dev`; otherwise `ffmpeg`/`yt-dlp` will not be found.

## Setup

```bash
bash scripts/setup.sh
```

This creates `.venv/`, installs the Python dependencies from `requirements.txt`,
installs npm dependencies for the root and `web/`, and tries to download the
Isophonics annotation archive for evaluation. If the download fails, setup warns
and continues without it — the app still runs. If a Python wheel is unavailable,
setup stops with an instruction to install a compatible Python and rerun.

Pinned versions verified for this release: FastAPI 0.165.0, uvicorn 0.54.0,
python-multipart 0.0.34, NumPy 2.5.5, SciPy 1.18.1, librosa 1.0.1,
soundfile 0.14.0, yt-dlp 2026.11.23, Pydantic 2.14.4, pytest 9.2.0,
httpx 0.28.1; React 19, Vite 6, TypeScript 5, Vitest 3.
Exact Python pins live in `requirements.txt`; npm ranges live in `package.json`
and `web/package.json`.

## Run

```bash
npm run dev
```

Starts the FastAPI backend on <http://localhost:8000> and the Vite frontend on
<http://localhost:5173> (the frontend proxies `/api` to the backend). `GET /api/health`
returns `{"ok": true}`. Uploaded audio and generated timelines live in
`data/songs/<32-hex-id>/` and are gitignored; nothing leaves the machine except an
explicit YouTube download/search request you initiate.

## Test

```bash
.venv/bin/python -m pytest -q   # 433 tests
npm test                        # same Python suite (root wrapper)
npm --prefix web test -- --run  # 75 React component/unit tests
npm --prefix web run build      # tsc --noEmit && vite build
```

All gates passed at the time of writing.

## Accuracy

**Blocked — no matching audio.** Isophonics publishes chord annotations but not the
recordings they describe, and no matching local audio is present. No accuracy numbers
are claimed. The metrics, targets (≥80% duration-weighted accuracy, <100 ms median
boundary error), and the exact command to run once you supply legally held matching
audio are in `docs/accuracy.md`. Synthetic test fixtures verify the metric code; they
are not measurements.

## Chord engine v2 (opt-in)

The default engine remains `legacy`. The in-house `nnls_v2` engine is registered in
the production factory and can be selected for **new** analyses with:

```bash
REA_CHORD_ENGINE=nnls_v2 npm run dev
```

The flag is read once at server import; stored analyses keep their own engine
identity and are never silently re-analysed. Display mode (beginner / intermediate /
advanced) is a view-time setting and does not re-run audio.

Accuracy v2 is **blocked, not passed**: no paired, checksum-verified GuitarSet audio
and annotations are present in this checkout, so no number is claimed and the Phase-7
gate (median improvement with no annotator regressing beyond tolerance) is **not
evaluable**. Per-metric status and folding rules are in `docs/accuracy-v2.md`; the
durable decision record is in `docs/accuracy-v2-decision.md`. Switching the default to
`nnls_v2` requires separate explicit approval and never follows automatically from a
benchmark run.

## Rights and third-party notices

Only analyze audio you are authorized to use. Prefer a file you already own; YouTube
ingest is a convenience, not a license. YouTube thumbnails in the search picker are
opt-in (they appear only when you open the picker) and are fetched directly from
YouTube's image host. The design otherwise works offline with no external fonts or
imagery. Annotation provenance and library/tool licenses are recorded in
`THIRD_PARTY_NOTICES.md`; do not bundle the Isophonics annotations in a release.

## Public-release TODOs

Zchord v1 is a single-user, localhost-only tool. Before exposing it publicly:

- **Authentication and per-user isolation** — there is no auth today; song ids are
  unguessable but unauthenticated, and the API is intended for one local user.
- **Rate limits and request-size limits** — add them at the edge/ASGI layer. Uploads
  are capped at 50 MiB and 15 minutes, but the body is spooled before the size check;
  search and analysis endpoints have no quotas. Subprocess timeouts are already set.
- **Production origin policy** — CORS is pinned to the two localhost dev origins;
  replace it with your real origin(s) and terminate HTTPS.
- **YouTube licensing/terms review** — downloading YouTube audio and using thumbnails
  may violate YouTube's terms in your jurisdiction; get legal review and consider a
  licensed source before shipping.
- **Operational hardening** — job writes are atomic (temp file + `os.replace`), but
  add locking if concurrent access is introduced, plus optional rejection of
  non-default ports/credentials in YouTube URLs and monitoring for failed jobs and
  subprocess errors.

None of these are required for local-first use. The security review and its deferred
items are archived at `~/security-audit-skill/dd97224281e5c31c/run-1/`, outside this
repository.
