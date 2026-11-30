# Offline Android app for Zchord — design

Date: 2026-11-30
Status: draft for approval

## Intent and why

An earlier conversation established a second target for Zchord: an Android app
that analyses audio **on the device** with no separate backend server. The user
picked the "package the finished browser-only app" approach after a performance
comparison with a native Kotlin port. The reason for the approach is that the
on-device engine already exists and is verified; the thing being added is a
phone shell, not a second implementation of chord recognition.

Success looks like: install an APK with no server running, choose an audio file
or record from the mic, get the same chord console (timeline, waveform,
fingerings, transpose/capo, local corrections) as the web page, and see the
same symbols as the Python golden engine.

## Goals

- Ship an Android APK whose analysis path makes **zero network calls** — not
  even `/api`. Model, WASM runtime and app code are inside the APK.
- File input and microphone recording work on-device; permission denial shows
  a clear error.
- Reuse `web/dist` from the browser-only build unchanged where possible:
  Worker DSP, ONNX inference, beats/key/meter/segments, React console,
  IndexedDB/localStorage corrections.
- Keep the existing verification story: golden parity, no `/api`, and a
  headless run on the same GuitarSet WAV with recorded timings.
- Build is reproducible from the repo with documented local toolchain setup.

## Non-goals / anti-goals

- No Material/Compose native UI in v1. The console is the responsive web UI
  from `web/local.html`; a native redesign is a separate project.
- No YouTube ingest, account, server storage, or network fetch of assets.
- No claim of native-level performance; measure on a real device instead.
- No use of the third-party Chord.ai APK's code, models or data. It stays a
  research reference only (gitignored, never shipped).

## Constraints and evidence

- The browser-only build already produces a working offline static app:
  - `web/dist` ~38 MB: `learned.onnx` 8.1 MB, ORT WASM 29 MB, app ~1 MB.
  - Relative Vite base verified for `/local.html` and `/repo/local.html`.
  - Headless Chromium: 22.3 s GuitarSet WAV → timeline in ~2 s, 0 `/api`
    requests, **173/173** symbols match `browser-golden.json`.
  - Local edits persist through `storage.ts` (IndexedDB with localStorage
    fallback); playback uses a blob URL; no fetch in the console components.
- Measured on this machine (desktop, not a phone): 22.3 s audio DSP 542 ms,
  WASM inference 297 ms; 224 s audio DSP 5.05 s, inference ~3.9 s projected.
  The DSP is the larger cost, which is why a native model-only port buys less
  than it appears to.
- Build environment: Arch Linux with Java 27 as default, no `ANDROID_HOME`,
  no device attached (`adb` present). Network access to Google and npm works.
  A local, non-root toolchain is required: download a Temurin JDK 21 tarball
  and Android command-line tools into a scratch directory and set
  `JAVA_HOME`/`ANDROID_HOME` per build; never require sudo.
- Capacitor 8.6.3 (`@capacitor/core`, `@capacitor/cli`, `@capacitor/android`)
  is the current release line; exact Gradle/AGP versions are a builder
  decision, made against the locally installed SDK.
- **Support floor:** modern Android WebView with WASM SIMD (Chrome/WebView 91+
  in practice). Older WebViews without SIMD are out of scope; no non-SIMD ORT
  asset or runtime fallback is planned. This is a deliberate scope decision,
  documented so users know the minimum.

## Approaches considered

1. **Capacitor wrapper of the static build (chosen).** Copy `web/dist` into
   an Android WebView app, add native permissions for mic/file access, ship
   all assets in the APK. Almost no engine rewrite; web UI and WASM run in
   the WebView. Trades native look and some WebView overhead for a working
   offline app quickly. Estimated 4-minute song processing ~15–30 s on a
   mid-range phone (unmeasured; must be verified).
2. **Thin WebView / Trusted Web Activity.** Less native code, but a TWA still
   fetches assets from a host and a bare WebView needs custom asset and
   permission plumbing. Rejected: breaks the offline-only requirement.
3. **Native Kotlin/Compose + `onnxruntime-android`.** Port DSP/music logic to
   Kotlin and build a native UI. Best integration and potentially ~1.5–3×
   faster inference, but a full rewrite of the engine and console; a
   Kotlin port of the DSP stays near JS speed unless the FFT is also ported
   to C++. Rejected for now because the user's requirement is about where
   processing happens, not about native UI.

## Decisions from the builder check

These were the only open scope questions; the user accepted these answers.

1. **Build the native mic plugin in v1, not deferred.** The WebView's
   `getUserMedia`/`MediaRecorder` path is attempted first, but a small Kotlin
   native Capacitor plugin (Java) is implemented as the reliable fallback so the mic button
   cannot ship as dead code. Its real-device behaviour will be marked pending
   until a device is available; the code and the error path are still built.
2. **Modern WebView only.** Target WASM SIMD; no non-SIMD runtime fallback.
3. **Automate file-upload verification; mic verification manual/pending.**
   `verify_android.py` drives the same WAV upload as `verify_browser.py`.
   Mic recording and permission-denial UX are exercised manually when a
   device is attached; automated mic input would need a device and a test
   hook, which are out of scope for v1.

## How (decided parts)

### Project layout

- Add `android/` as a standard Capacitor Android project with generated
  Gradle files and `MainActivity`, committed to the repo. Add
  `capacitor.config.ts` pointing at `web/dist` with an explicit `appId`.
- Add `@capacitor/core`, `@capacitor/cli`, `@capacitor/android` to
  `web/package.json`; add an npm script to build the web app and run
  `cap sync android`. Commit only generated project files and source; ignore
  `build/`, `.gradle/`, `local.properties` and SDK/JDK downloads.
- Add `scripts/setup_android_toolchain.sh` (downloads JDK 21 + Android SDK
  command-line tools into `/tmp/opencode/android-toolchain`, accepts the
  SDK licences non-interactively) and `scripts/build_android.sh` (web build →
  `cap sync` → `gradlew assembleDebug`). Both are explicit and non-root.

### Runtime and permissions

- The WebView serves bundled assets from Capacitor's local scheme; every
  asset URL in the web app already resolves via `assetBaseUrl()`, so no
  source change should be needed for packaging. If the scheme breaks a
  `fetch`, fix it in `features.ts` rather than hardcoding a URL.
- Declare `RECORD_AUDIO` in `AndroidManifest.xml`. Try the existing
  `getUserMedia`/`MediaRecorder` path in the WebView first; when unavailable,
  use a small native Capacitor plugin (Java, matching Capacitor's generated
  `MainActivity.java`; no Kotlin Gradle setup) that records via
  `MediaRecorder` and returns base64 audio plus MIME type. `LocalPage.analyseBlob`
  accepts a `Blob` today, so the plugin result is decoded into a `Blob` before
  analysis — no change to the Worker protocol.
- File selection uses the standard `<input type="file">`; Capacitor's
  `WebChromeClient` opens the Android file picker. No upload occurs.
- WebView devtools are enabled for debug builds so the same CDP-based
  verification script can drive the app.

### Verification and performance

- Add `scripts/verify_android.py`: install the debug APK via `adb`, forward
  the WebView devtools socket to port 9222, then reuse the CDP flow from
  `scripts/verify_browser.py` on the bundled `local.html` with the same
  GuitarSet WAV asset (pushed via `adb push`). Assert 0 `/api` requests,
  173/173 golden symbol parity, and record the upload→timeline wall time on
  the device.
- Mic and permission-denial checks are listed as manual/pending in
  `docs/browser-only.md` until a device is attached.
- Keep Vitest (web), pytest (Python) and `npm run build` green; Android
  changes are additive.
- Report measured phone time rather than the estimates above. If no device
  can be attached, the APK build still must succeed and the doc must say the
  device verification is pending — no performance claim without evidence.

## Decisions left to the builder

- Exact Capacitor/Gradle/AGP versions and local SDK packages, chosen to work
  with the locally installed JDK 21.
- Where to store the test WAV for verification (assets vs. `adb push`).
- Native app name/icon and version code; keep defaults until the user cares.
- Debug signing configuration.

## Risks

- Android WebView WASM/SIMD and `MediaRecorder` behaviour vary by device; the
  native plugin keeps mic input viable on devices where WebView recording
  fails, but SIMD-less devices are explicitly unsupported.
- WebView memory pressure on low-end phones with a 29 MB WASM runtime; the
  single-thread build avoids COOP/COEP and extra threads.
- No device attached today: the build is verifiable locally, but real phone
  timings and mic behaviour require the user to connect a device or provide
  an emulator.
