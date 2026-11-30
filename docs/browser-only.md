# Browser-only local analysis

`web/local.html` is a static, server-free entry point. Audio is decoded, analysed
and stored entirely in the browser; no `/api` request is made. Serve `web/dist`
from any static host after `npm --prefix web run build`.

## What works

- Drop an audio file or record from the microphone.
- Chord timeline, wave view, playback, transpose/capo, Basic/Precise-style
  display and local chord corrections (saved in browser storage).
- Detected key, BPM and meter are estimates from the browser worker, not the
  Python engine's NNLS/PLP outputs.

## What does not work

- **YouTube ingest** — yt-dlp cannot run in a browser and YouTube blocks direct
  audio fetches. Use the local-server app for YouTube.
- Boundary parity with the Python engine is not claimed. Golden tests compare
  symbols with the learned engine and boundaries with Python segmentation given
  the same beats; the browser's beat tracker is a separate approximation.

## Measured end-to-end

Headless Chromium 159, static server on localhost, 3:44 GuitarSet mono-mic WAV:

| measure | value |
|---|---|
| Upload → chord timeline | ~2 s |
| `/api` network requests | 0 |
| Detected key / BPM / meter | Eb / 117 / 3/4 |

Captures: `.impeccable/review/local-desktop.png` and `local-mobile.png`.

## Size caveat

The current static bundle is **~99 MB**: ~8.5 MB ONNX model, ~15–29 MB
`onnxruntime-web` WASM variants (bundled plus copied assets), and the JS/CSS app.
That is a large first download. The inference itself is fast; reducing the ORT
payload is the next optimization if this build is deployed publicly.

## Rebuild the golden fixture

```bash
python scripts/make_browser_golden.py
```

It writes `tests/fixtures/browser-golden.json` from the local learned engine.
