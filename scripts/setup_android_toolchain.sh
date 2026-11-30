#!/usr/bin/env bash
# Bootstrap a local, non-root Android toolchain + Capacitor project.
#
# Downloads a Temurin JDK 21 tarball and Android command-line tools into
# /tmp/opencode/android-toolchain (no sudo, nothing installed system-wide),
# accepts SDK licences non-interactively, installs platforms;android-36 and
# build-tools;36.0.0, ensures the Capacitor Android project exists at
# web/android, and writes web/android/local.properties with sdk.dir.
#
# Prints the resolved JAVA_HOME and ANDROID_HOME paths.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WEB_DIR="$REPO_ROOT/web"
ANDROID_DIR="$WEB_DIR/android"

TOOLCHAIN_DIR="${ANDROID_TOOLCHAIN_DIR:-/tmp/opencode/android-toolchain}"
JDK_HOME="$TOOLCHAIN_DIR/jdk-21"
ANDROID_HOME_DIR="$TOOLCHAIN_DIR/android-sdk"
CMDLINE_TOOLS_VERSION="14742923" # known-good linux cmdline-tools release

case "$(uname -m)" in
  x86_64|amd64) ADOPTIUM_ARCH="x64" ;;
  aarch64|arm64) ADOPTIUM_ARCH="aarch64" ;;
  *) echo "unsupported architecture: $(uname -m)" >&2; exit 1 ;;
esac

mkdir -p "$TOOLCHAIN_DIR/downloads"

# --- Temurin JDK 21 --------------------------------------------------------
if [ ! -x "$JDK_HOME/bin/java" ]; then
  echo "Downloading Temurin JDK 21..." >&2
  jdk_tarball="$TOOLCHAIN_DIR/downloads/temurin-21-jdk-linux-${ADOPTIUM_ARCH}.tar.gz"
  curl -fsSL -o "$jdk_tarball" \
    "https://api.adoptium.net/v3/binary/latest/21/ga/linux/${ADOPTIUM_ARCH}/jdk/hotspot/normal/eclipse"
  extract_dir="$(mktemp -d "$TOOLCHAIN_DIR/downloads/jdk-extract.XXXXXX")"
  tar -xzf "$jdk_tarball" -C "$extract_dir"
  inner_dir="$(find "$extract_dir" -mindepth 1 -maxdepth 1 -type d -name 'jdk-*' | head -n1)"
  [ -n "$inner_dir" ] || { echo "unexpected JDK tarball layout" >&2; exit 1; }
  rm -rf "$JDK_HOME"
  mv "$inner_dir" "$JDK_HOME"
  rm -rf "$extract_dir"
fi

# --- Android command-line tools --------------------------------------------
SDKMANAGER="$ANDROID_HOME_DIR/cmdline-tools/latest/bin/sdkmanager"
if [ ! -x "$SDKMANAGER" ]; then
  echo "Downloading Android command-line tools..." >&2
  cmdline_zip="$TOOLCHAIN_DIR/downloads/commandlinetools-linux-${CMDLINE_TOOLS_VERSION}_latest.zip"
  curl -fsSL -o "$cmdline_zip" \
    "https://dl.google.com/android/repository/commandlinetools-linux-${CMDLINE_TOOLS_VERSION}_latest.zip"
  extract_dir="$(mktemp -d "$TOOLCHAIN_DIR/downloads/cmdline-extract.XXXXXX")"
  unzip -q "$cmdline_zip" -d "$extract_dir"
  mkdir -p "$ANDROID_HOME_DIR/cmdline-tools"
  rm -rf "$ANDROID_HOME_DIR/cmdline-tools/latest"
  mv "$extract_dir/cmdline-tools" "$ANDROID_HOME_DIR/cmdline-tools/latest"
  rm -rf "$extract_dir"
fi

export JAVA_HOME="$JDK_HOME"
export ANDROID_HOME="$ANDROID_HOME_DIR"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$PATH"

# --- Accept SDK licences non-interactively + install packages --------------
echo "Accepting SDK licences and installing android-36 + build-tools 36.0.0..." >&2
(yes || true) | "$SDKMANAGER" --licenses >/dev/null
"$SDKMANAGER" "platforms;android-36" "build-tools;36.0.0"

# --- Capacitor Android project ---------------------------------------------
if [ ! -f "$WEB_DIR/capacitor.config.ts" ]; then
  echo "web/capacitor.config.ts not found" >&2
  exit 1
fi

cd "$WEB_DIR"
npm install --no-audit --no-fund
npm run build

if [ ! -f "$ANDROID_DIR/gradlew" ]; then
  npx cap add android
fi

# Required SDK levels for the generated project.
# Capacitor generates variables.gradle; normalize the name to variable.gradle.
VARIABLE_GRADLE="$ANDROID_DIR/variable.gradle"
if [ -f "$ANDROID_DIR/variables.gradle" ] && [ ! -f "$VARIABLE_GRADLE" ]; then
  mv "$ANDROID_DIR/variables.gradle" "$VARIABLE_GRADLE"
  sed -i 's|apply from: "variables.gradle"|apply from: "variable.gradle"|' "$ANDROID_DIR/build.gradle"
fi
if [ -f "$VARIABLE_GRADLE" ]; then
  sed -i -E \
    -e 's/minSdkVersion = [0-9]+/minSdkVersion = 30/' \
    -e 's/compileSdkVersion = [0-9]+/compileSdkVersion = 36/' \
    -e 's/targetSdkVersion = [0-9]+/targetSdkVersion = 36/' \
    "$VARIABLE_GRADLE"
fi

# Point Gradle at the local SDK.
mkdir -p "$ANDROID_DIR"
printf 'sdk.dir=%s\n' "$ANDROID_HOME" > "$ANDROID_DIR/local.properties"

# --- Report ----------------------------------------------------------------
echo "JAVA_HOME=$JAVA_HOME"
echo "ANDROID_HOME=$ANDROID_HOME"
