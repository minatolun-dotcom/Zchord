# Browser-only local chord analysis — design

Date: 2026-11-30
Status: draft for approval

## Intent and why

Allow a static hosted page to analyse audio entirely on the user's device, with
no backend server. File upload and microphone input are in scope; YouTube ingest
is not (yt-dlp cannot run in a browser and YouTube blocks direct audio fetches).
The spike proved the trained model runs in `onnxruntime-web` WASM with 100%
symbol agreement and ~4 s projected inference for a 4-minute song.

## Goals

- A static build (any host) uploads a file or records from the mic and produces
  the same chord timeline, fingerings and display modes as the local app.
- All analysis runs in a Web Worker on the user's CPU; no `/api` calls.
- Results and source audio stay in the browser (IndexedDB / in-memory URL), with
  no upload.
- Reuse the existing React display components and design tokens.

## Non-goals / anti-goals

- No YouTube search or download.
- No backend, no server-side storage, no account.
- No claim of identical accuracy to the Python pipeline until golden tests pass.
- No new runtime dependency beyond `onnxruntime-web` (WASM assets bundled).

## Constraints and evidence

- Model: `data/models/learned.pt` (our own, trained on GuitarSet CC BY 4.0)
  exported to ONNX with inlined weights (~8.5 MB).
- Features: 16 kHz mono, 2048-point Hann STFT, hop 256, 128 mel bands,
  `log1p(mel/eps)`, local mean subtraction, 16-frame groups at hop 8.
- Vocab: 12 roots × 9 qualities + N; model input `[steps,1,128,16]`.
- Default engine's accuracy is not the target; the learned model is.

## Approaches

1. **TypeScript/Web Worker port (chosen).** Port features, model inference,
   beats, key and segmentation to a worker; reuse React UI. Biggest work is the
   DSP port, but the model half is proven.
2. Pyodide/WASM Python — rejected: required scientific wheels are unavailable
   or impractically large.
3. Server-assisted inference — rejected: not local-only.

## How

### Pipeline worker (`web/src/local/analysis.worker.ts`)

- Accepts `Float32Array` audio + sample rate via structured clone/transfer.
- Resamples to 16 kHz; computes STFT via an internal radix-2 FFT; generates the
  128 mel filterbank from the args (fmin 0, fmax clamped to 8 kHz); log and
  local-normalise; groups 16 frames at hop 8.
- Loads `onnxruntime-web` once, runs the model in batches of 400 steps on the
  WASM provider, decodes class indices to symbols.
- Beat grid: mel-flux onset envelope → autocorrelation tempo → evenly spaced
  beats with a refinement pass; no `librosa.beat_track` dependency.
- Key: chord-root histogram with diatonic weighting and windowed Viterbi;
  no separate chroma model.
- Segments: port the server's run grouping, 0.5-beat minimum duration,
  0.25-beat snap and monotonicity rules.
- Emits `{segments, beats, bpm, key, meter, progress}` messages so the UI can
  show the same step list as the backend page.

### Local app shell (`web/src/local/LocalPage.tsx`, `web/local.html`)

- Vite multi-page build; relative asset base for portable static hosting.
- Landing gains "Analyse in this browser" alongside the existing local-server
  flow (which stays intact).
- File drop and mic recording produce audio buffers; mic uses `MediaRecorder`
  or `AudioWorklet`, with a clear stop/analyse control.
- Reuse `ChordTimeline`, `FretboardDiagram`, `Player`, `ModeSwitch`-equivalent
  Basic/Precise and display logic. Audio playback uses a blob URL.
- Voicing: port the existing DP generator to TS so no `/api` call is needed.
- Results stored in IndexedDB with a small library list; no server writes.

### Assets and hosting

- `web/public/models/learned.onnx` is committed (our own model, CC BY 4.0
  training data attribution in docs). First load downloads ~8.5 MB.
- No service worker initially; static hosting works from any host.

## Verification

- Golden tests: JS worker vs Python on synthetic tones and one GuitarSet
  excerpt — mel/filterbank, symbols and segment boundaries within tolerance.
- Vitest for worker and local page; web build; headless Chromium end-to-end
  on a real uploaded WAV with timing and output snapshot.
- No `/api` request may occur in browser mode (tested by intercepting fetch).

## Decisions left to plan

Exact beat algorithm details, IndexedDB schema, and whether the model is
committed or fetched on first use are builder decisions.

## Decisions recorded

- **Artifacts are committed and exact.** Our own trained checkpoint is exported
  to `web/public/models/learned.onnx` with inlined weights (single 109-way head,
  dynamic batch axis, opset 18). The mel filterbank and window are shipped as raw
  Float32 binaries under `web/public/models/` so the browser never regenerates
  them differently. Their source is our own config: 16 kHz, 2048-point Hamming
  (symmetric) window, hop 256, 128 mel bands, fmin 0 / fmax 11025 clamped to
  Nyquist, librosa-style slaney normalization, `eps=1.0`, local-mean radius 100,
  16-frame groups at hop 8.
- **Golden baseline:** the local learned engine for symbols; Python
  `build_segments` fed the *same* beat times for boundaries. Beats themselves
  are compared only on tempo (±5 BPM), since the worker uses its own mel-flux
  tracker rather than PLP — no false claim of beat parity.
- **Full evidence shape:** the worker emits segments, beats, bpm, key,
  key_regions, meter, match_strength and bass/inversion flags. Key regions come
  from the existing Krumhansl profiles and Viterbi applied to a chord-root
  chroma built from predictions; `match_strength` is a bounded top-1/top-2 logit
  margin, not the server's NNLS margin. These are documented approximations,
  not claimed identical to the Python engine.
- **Single-thread WASM.** The spike's 297 ms was measured with the default
  `onnxruntime-web` WASM build without COOP/COEP headers; no multithreaded
  build or special hosting headers are required.
- **Full console with local edits.** The browser page mirrors the current song
  console (wave/grid/chords, transpose/capo, Roman numerals, fingerings and
  correction picker). Corrections are written to IndexedDB, never to `/api`.
  `Player` and `Waveform` gain audio-buffer/blob-URL inputs so the console
  components make no backend calls in browser mode.
