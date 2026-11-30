#!/usr/bin/env bash
# Verify the local, non-root Android toolchain is ready.
# Exits non-zero (with "toolchain not ready") unless:
#   - $JAVA_HOME/bin/java -version reports Java 21
#   - $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager --version succeeds
#   - web/android/gradlew exists
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

fail() {
  echo "toolchain not ready: $*" >&2
  exit 1
}

# Fall back to the local toolchain produced by setup_android_toolchain.sh when
# JAVA_HOME / ANDROID_HOME are not already set in the environment.
TOOLCHAIN_DIR="${ANDROID_TOOLCHAIN_DIR:-/tmp/opencode/android-toolchain}"
JAVA_HOME="${JAVA_HOME:-$TOOLCHAIN_DIR/jdk-21}"
ANDROID_HOME="${ANDROID_HOME:-$TOOLCHAIN_DIR/android-sdk}"

# --- Java 21 ---------------------------------------------------------------
[ -x "$JAVA_HOME/bin/java" ] || fail "java not found at $JAVA_HOME/bin/java"

java_version_output="$("$JAVA_HOME/bin/java" -version 2>&1)" \
  || fail "could not run $JAVA_HOME/bin/java -version"

# e.g. openjdk version "21.0.13.1" 2026-11-18 -> raw=21.0.13.1 -> major=21
java_raw="$(printf '%s\n' "$java_version_output" | sed -n 's/.*version "\([^"]*\)".*/\1/p' | head -n1)"
java_major="${java_raw%%.*}"
[ "$java_major" = "21" ] || fail "Java 21 required, got: ${java_raw:-unknown}"

# --- Android SDK -----------------------------------------------------------

sdkmanager="$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"
[ -x "$sdkmanager" ] || fail "sdkmanager not found at $sdkmanager"
"$sdkmanager" --version >/dev/null 2>&1 || fail "sdkmanager --version failed"

# --- Capacitor Android project --------------------------------------------
[ -f "$REPO_ROOT/web/android/gradlew" ] || fail "web/android/gradlew not found"

echo "toolchain ready"
