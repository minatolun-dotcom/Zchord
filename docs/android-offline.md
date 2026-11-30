# Offline Android app (Capacitor)

The Android app bundles the same offline analysis page as
[`docs/browser-only.md`](browser-only.md) in a debug APK. Its entry page is the
built `local.html`; analysis runs entirely inside the app with no server and no
`/api` requests.

## Support floor

Chrome/WebView 91 or newer is required. The bundled ONNX Runtime Web WASM uses
SIMD, and Chrome/WebView 91 is the support floor for it; an older system WebView
may fail to load the model. The Gradle project pins `minSdkVersion = 30`
(Android 11), `compileSdkVersion = 36` and `targetSdkVersion = 36`, but WebView
is updated independently of the OS — check the device's WebView version if the
model fails to load.

## Build (local, non-root toolchain)

From the repo root:

```bash
bash scripts/setup_android_toolchain.sh  # one-time: JDK 21 + SDK in /tmp/opencode/android-toolchain
bash scripts/check_android_toolchain.sh  # preflight: toolchain, offline entry, docs
bash scripts/build_android.sh            # build web, stage local page + test.wav, cap sync, assembleDebug
```

`setup_android_toolchain.sh` downloads a Temurin JDK 21 and the Android
command-line tools into `/tmp/opencode/android-toolchain`, accepts SDK licences
and installs `platforms;android-36` + `build-tools;36.0.0`. No sudo and nothing
installed system-wide; it prints the resolved `JAVA_HOME` / `ANDROID_HOME`.
The check and build scripts reuse that local toolchain by default (override with
`JAVA_HOME`, `ANDROID_HOME` or `ANDROID_TOOLCHAIN_DIR`).

The debug APK lands at:

```
web/android/app/build/outputs/apk/debug/app-debug.apk
```

`build_android.sh` builds the web app, copies `dist/local.html` over
`dist/index.html` (the Capacitor `webDir: "dist"` entry point), stages
`test.wav` (the 22.3 s GuitarSet mono-mic WAV), then runs `cap sync` and
`assembleDebug`. The page, `learned.onnx`, mel/window binaries, ORT WASM runtime
and `test.wav` are all shipped **inside the APK**, so file upload analysis works
offline after install.

## Verify on a device

```bash
python3 -m venv .venv          # one-time: create a virtual environment
pip install websockets
python scripts/verify_android.py
```

If the system Python lacks `websockets`, install it in the virtual environment
and run `python scripts/verify_android.py` with that Python active.
With an attached device (`adb
get-state` returns `device`) the script installs the debug APK, launches
`com.zchord.offline`, finds the `webview_devtools_remote_<pid>` socket in
`/proc/net/unix`, forwards CDP port 9222, connects to the existing page, injects
the same hook as `verify_browser.py`, opens the bundled `http://localhost/index.html`,
uploads the bundled `test.wav`, and asserts **0 `/api` requests and 173/173
golden symbols** via `assert_golden`. It prints a measured `analysis wall time`
from that on-device run.

If no device is attached the script prints `DEVICE_PENDING: no Android device
attached` and exits **2**. That is a pending check — neither a pass nor a build
failure. To turn it into a real run: enable USB debugging and attach a phone (or
start an emulator) so `adb devices` lists it as `device`, rebuild/install with
`bash scripts/build_android.sh`, then rerun `python scripts/verify_android.py`.
`--device-pending-ok` makes the no-device case exit 0 instead of 2 for CI; the
`DEVICE_PENDING` line is still printed.

**On-device status: pending.** No device was attached here, so no on-device run
was performed and **no phone timing is claimed**. The desktop browser check
(`python scripts/verify_browser.py`) passed 173/173 in headless Chromium; that
timing is a desktop measurement, not a phone measurement.

## Microphone UX — manual / pending

The WebView first tries `getUserMedia` recording and falls back to the native
`AudioRecorderPlugin` (`RECORD_AUDIO`) when WebView cannot record. Runtime
permission dialogs and the record → analyse flow must be exercised by hand on a
real phone: **manual/pending**, not covered by the automated golden check (which
uses the bundled `test.wav` upload). Confirm the mic permission is granted and a
recorded clip yields a chord timeline with no `/api` requests.
