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

# Build web app + sync into the Android project (npm scripts run in web/).
cd "$WEB_DIR"
npm run android:build

# Assemble the debug APK. Cap commands run from web/; Gradle from web/android.
cd "$ANDROID_DIR"
./gradlew assembleDebug

[ -f "$APK" ] || { echo "APK not produced at $APK" >&2; exit 1; }
echo "APK: $APK"
