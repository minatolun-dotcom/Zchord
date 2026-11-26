# Zchord — design

Date: 2026-11-26
Status: awaiting approval (nothing is built until this is approved)

## Intent and why

A local-first website that shows the chords of a song, with acoustic guitar first and other instruments later. The aim is to play along with a song you have: correct chord names **and** correct positions in the song, in an interface that is simple and pleasant to use. It runs on this machine now; the same API should be able to serve a public version later.

## Goals

- Landing page: drop an audio file, paste a YouTube link, or open a "Find on YouTube" popup, search by song name, and click a result. Selecting a song takes you to its own song page.
- Song page: audio player, accurate chord timeline, acoustic-guitar fretboard diagram at the playhead, instrument switcher (guitar active; others visibly later), click a chord to correct it.
- Inputs: local audio files and YouTube links (opt-in, with a rights notice). Nothing is uploaded to a third-party analysis service.
- Accuracy: duration-weighted chord-symbol accuracy and chord-boundary timing are measured, not assumed.
- A polished, calm tool UI — not a gray wireframe.
- Clean API boundary so a later public deployment needs a deployment/security pass, not a rewrite.

## Non-goals and anti-goals

- No lyrics transcription, no vocal separation, no DAW/editing features in v1 (the reference app's Whisper/lyrics path is out of scope).
- No accounts, hosting, or public release in v1.
- No reuse of Chord.ai's models, weights, or bundled data. REA inspection was read-only static inventory; its nested archives are encrypted and will not be cracked.
- Anti-goal: a timeline that looks convincing but reports wrong chords or wrong positions. That is worse than no result.
- Anti-goal: a setup process so heavy that the app never gets run.

## Constraints

- Host: Arch Linux x86_64; Node v26.13.1, npm 12.2.3, Python 3.14.10, ffmpeg, `ps` (procps-ng) present.
- Only Python 3.14 is installed (no `uv`). Setup uses it; if a required wheel is unavailable, setup stops with a manual instruction to install a compatible interpreter. Python 3.14 is not pinned (my call).
- npm's global prefix is `/usr` and sudo is not passwordless; CLI-style tools go under `~/.local` with PATH updated in shell config.
- YouTube search/download via `yt-dlp` may be rate-limited or blocked, and carries ToS implications: use only audio you are authorized to analyze, show a rights note in the UI, and keep an "open in YouTube" fallback if extraction fails.
- Before anything is public: run the cloudflare-security-audit skill and add auth, rate limits, and URL validation at the edge.

## Approaches considered

1. **Python analysis backend + React web UI (chosen).** FastAPI handles ingest, `ffmpeg` normalization, chord analysis, and result persistence; Vite/React handles the two pages. Real models run server-side, the same API can later be containerized, and YouTube search works without a browser CORS/ToS workaround. Cost: a local Python environment and model weights downloaded once.
2. **Browser-only WASM.** Static site, no server, great privacy — but model quality and CPU vary per browser, and YouTube extraction is effectively impossible client-side. It contradicts a stated requirement, so rejected.
3. **Replicate the reference APK's model ensemble.** Would need its encrypted weights and proprietary data; IP risk and unnecessary complexity. Rejected — we learn the architecture from REA and implement independently.

## Design

### Structure and stack

- `web/` — Vite + React + TypeScript. Two routes: `/` (landing) and `/song/:id` (song page).
- `server/` — FastAPI + Python. Endpoints: `POST /api/songs/upload`, `POST /api/songs/youtube`, `GET /api/youtube/search?q=`, `GET /api/songs/:id`, `PATCH /api/songs/:id/segments`, `GET /api/health`.
- Analysis execution (my call): `POST` returns `{id, status}` immediately; work runs as a FastAPI background task that writes `analysis.json` with `status: queued|processing|ready|failed`. The song page polls `GET /api/songs/:id` about once a second until `ready` or `failed`. No separate worker process or supervisor in v1 — enough for local, single-user use.
- `scripts/setup.sh` — check prerequisites, create a Python venv, install deps, `npm install`, download model weights with checksum verification, print `npm run dev` instructions.
- `data/songs/<id>/` — audio (converted WAV), `analysis.json`, `meta.json`. No database in v1. Song ids are generated, never taken from user text.
- One command (`npm run dev`) starts both frontend and backend.

### Ingest

- Upload: multipart → validate extension, size, duration → `ffprobe` → `ffmpeg` to mono 22,050 Hz WAV.
- YouTube link: validate URL host → `yt-dlp` bestaudio → `ffmpeg` to WAV. Failure returns a clear error and offers "open in YouTube" instead.
- YouTube search: `yt-dlp ytsearch8:<query> --dump-json --flat-playlist` → title, channel, duration, thumbnail, URL. No API key needed locally. Clicking a result starts analysis of that URL and navigates to `/song/:id` in a loading state. Later public deployment may swap in the official YouTube Data API.
- All subprocess calls use argv arrays (no shell interpolation); paths and URLs are validated.

### Chord analysis — accuracy is the requirement

- Frame-level chord recognition with MIREX-style labels (`C:(1,3,5)` → display `C`), producing `{start, end, chord, confidence}` segments.
- v1 chord vocabulary (my call): major, minor, 7, maj7, m7, sus2, sus4, dim, aug, add9 and `N` for silence/no-chord, across 12 roots with common enharmonic spellings. Slash chords and extended/altered chords normalize to the nearest supported symbol for v1 and are listed as a known limitation.
- Beat tracking (madmom or librosa) supplies a beat grid. Chord boundaries snap to the nearest beat only within a small tolerance; very short chords are preserved rather than smoothed away. A Viterbi transition prior removes implausible jumps.
- During implementation, evaluate two candidate recognizers against each other on a small real-song set: (a) CQT chroma + HMM baseline, (b) an open pretrained chord CRNN/ONNX model with an acceptable license. Ship the more accurate one; keep the baseline as a fallback if weights are unavailable.
- Ground truth (your decision): a public boundary-level chord benchmark with MIREX labels (Isophonics / RWC), downloaded once during setup. The accuracy report names the dataset and exact track list. If it cannot be obtained, milestone 3 is blocked and reported rather than replaced with guesses.
- Acceptance numbers are recorded in `docs/accuracy.md`: duration-weighted chord-symbol accuracy and median/90th-percentile boundary error in milliseconds, measured on that benchmark. Initial target to confirm after measuring the baseline: ≥80% duration-weighted accuracy and median boundary error <100 ms on clean acoustic tracks. Messier mixes are reported with confidence, not hidden.
- Model license bar (your decision): permissive licenses only (MIT / Apache / BSD / CC-BY), with attribution recorded. A candidate that does not meet this bar is not downloaded.
- Click-to-correct is a fallback for the remaining errors: click a chord block, choose a different chord, save the correction into `analysis.json`. Dragging boundaries is a later enhancement, not v1.

### Fingerings and instruments

- A small local music-theory module maps a chord symbol + tuning (`E2,A2,D3,G3,B3,E4`) to playable fret positions (frets 0–12, prefer low positions) and returns data for an SVG fretboard diagram. All voicings are generated here — no bundled proprietary chord dictionaries.
- Instrument switcher shows Acoustic guitar active; Ukulele, Piano, Bass, Mandolin, Banjo appear disabled with "coming later". Extending the module to them later is a small change.

### Visual direction (impeccable, Operate mode)

- A calm "workbench for music" world: warm off-white / deep ink surfaces, one accent color, monospace for timings and chord symbols, generous spacing, real SVG fretboard diagrams, subtle motion for the playhead and active chord block.
- Tokens live in one CSS variables file; responsive to tablet width; accessible contrast and keyboard operability. No gray-box wireframe styling.
- During implementation, run `impeccable init` → `new-work` to record PRODUCT.md / DESIGN.md before UI edits; read `craft-floor.md` immediately before any UI edit; verify rendered screens at shipping sizes with `impeccable shot`.

### Security and privacy

- Validate all paths (no traversal via song id), all URLs (no SSRF), and all file types/sizes. Never pass user text to a shell.
- Frontend talks only to the local backend; CORS limited to localhost in dev; no secrets in the frontend.
- Before public: cloudflare-security-audit, rate limiting, auth/quotas, and a decision on YouTube access method.

## Milestones

1. Repo skeleton, setup script, health endpoint, polished landing page shell.
2. YouTube search popup + paste-link + upload → ingest → song page loading state.
3. Chord pipeline + accuracy evaluation + `docs/accuracy.md`.
4. Timeline, fretboard diagrams, confidence display, click-to-correct.
5. Tests, security pass, README and final visual polish.

## Testing and verification

- Unit: chord label normalization, segment snapping, voicing generation, URL/path validation.
- Integration: short generated audio with a known chord through the full pipeline; API upload/search validation; frontend landing → song navigation.
- Before claiming done: `pytest`, `npm run build`, frontend tests, and a manual browser smoke test at desktop and tablet widths.

## Left to the builder

- Which permissive recognizer wins the accuracy evaluation, and which tracks from the public benchmark are used.
- Final visual tokens and typography (via impeccable's new-work flow).
- Exact order in which the remaining instruments are added after v1.
- Whether public deployment uses yt-dlp or the official YouTube API (decided at the public-release security pass).
