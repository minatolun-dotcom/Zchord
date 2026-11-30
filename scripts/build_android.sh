#!/usr/bin/env bash
# Build a debug APK with the local, non-root toolchain from
# setup_android_toolchain.sh. Output:
#   web/android/app/build/outputs/apk/debug/app-debug.apk
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WEB_DIR="$REPO_ROOT/web"
ANDROID_DIR="$WEB_DIR/android"

TOOLCHAIN_DIR="${ANDROID_TOOLCHAIN_DIR:-/tmp/opencode/android-toolchain}"

export JAVA_HOME="${JAVA_HOME:-$TOOLCHAIN_DIR/jdk-21}"
export ANDROID_HOME="${ANDROID_HOME:-$TOOLCHAIN_DIR/android-sdk}"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$PATH"

APK="$ANDROID_DIR/app/build/outputs/apk/debug/app-debug.apk"

# Build the web app, then stage the offline local page as the Capacitor entry
# point. Vite emits both local.html and index.html; the Android app must open
# the local analysis page, so replace dist/index.html after the build.
cd "$WEB_DIR"
npm run build
cp dist/local.html dist/index.html

# Stage the golden test WAV so the bundled UPLOAD expression works offline
# on-device; must land in dist/ before cap sync. Non-fatal when the fixture is
# absent: the app still builds, but on-device golden verification will report
# the missing test.wav. Fixture: tests/fixtures/test.wav.
TEST_FIXTURE="$REPO_ROOT/tests/fixtures/test.wav"
if [ -f "$TEST_FIXTURE" ]; then
  cp "$TEST_FIXTURE" "$WEB_DIR/dist/test.wav"
else
  echo "warning: test fixture not found at $TEST_FIXTURE; staging test.wav skipped; on-device verification will report the missing fixture" >&2
fi

# Sync the staged dist into the Android project (Cap commands run from web/).
npm run android:sync

# Assemble the debug APK. Gradle runs from web/android.
cd "$ANDROID_DIR"
./gradlew assembleDebug

[ -f "$APK" ] || { echo "APK not produced at $APK" >&2; exit 1; }
echo "APK: $APK"
