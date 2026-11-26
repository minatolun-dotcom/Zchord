# Zchord

Local-first chord recognition web app. Drop in an audio file or a YouTube link and get a
chord timeline with guitar fingerings. Nothing is uploaded to a third-party analysis
service.

## Setup

Requires Node, npm, Python 3, and ffmpeg.

```bash
bash scripts/setup.sh
```

This creates `.venv/`, installs Python and npm dependencies, and prints the run
instructions. If a Python wheel is unavailable, setup stops with an instruction to
install a compatible Python and rerun.

## Run

```bash
npm run dev
```

Starts the FastAPI backend on <http://localhost:8000> and the Vite frontend on
<http://localhost:5173>. The backend exposes `GET /api/health`, which returns
`{"ok": true}`.

## Test

```bash
npm test
```
