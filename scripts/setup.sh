#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

echo "Checking prerequisites..."
for tool in node npm python3 ffmpeg; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "Missing prerequisite: $tool" >&2
        exit 1
    fi
done

echo "Creating Python virtual environment..."
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi

echo "Installing Python dependencies..."
if ! .venv/bin/python -m pip install -r requirements.txt; then
    echo "Python dependency installation failed on $(python3 --version 2>&1)." >&2
    echo "Install a compatible Python and rerun." >&2
    exit 1
fi

echo "Installing Node dependencies..."
npm install

if [ -f web/package.json ]; then
    echo "Installing web dependencies..."
    npm --prefix web install
fi

# Evaluation data only (no audio): Isophonics / The Beatles MIREX-style .lab
# annotations. Source, rights and hash are also recorded in THIRD_PARTY_NOTICES.md.
BENCHMARK_URL="https://isophonics.net/files/annotations/The%20Beatles%20Annotations.tar.gz"
BENCHMARK_SHA256="e642f7f999c1df791326358050ce6cbb99684137c1d9cdd3e89dae6e87c81fdc"
BENCHMARK_ROOT="data/benchmark"
BENCHMARK_ANNOTATIONS="$BENCHMARK_ROOT/annotations"

install_benchmark() {
    if find "$BENCHMARK_ANNOTATIONS" -type f -name '*.lab' -print -quit 2>/dev/null | grep -q .; then
        echo "Benchmark annotations already present."
        return 0
    fi

    for tool in curl sha256sum tar; do
        if ! command -v "$tool" >/dev/null 2>&1; then
            echo "Cannot install benchmark: missing prerequisite $tool." >&2
            return 0
        fi
    done

    echo "Downloading Isophonics chord annotations (annotations only, no audio)..."
    mkdir -p "$BENCHMARK_ROOT"
    local archive="$BENCHMARK_ROOT/The_Beatles_Annotations.tar.gz"
    if ! curl -fsSL --connect-timeout 15 --retry 3 --max-time 600 \
        -o "$archive" "$BENCHMARK_URL"; then
        echo "Benchmark unavailable: download failed; rerun scripts/setup.sh with network access." >&2
        rm -f "$archive"
        return 0
    fi

    local actual
    actual="$(sha256sum "$archive" | awk '{print $1}')"
    if [ "$actual" != "$BENCHMARK_SHA256" ]; then
        echo "Benchmark checksum mismatch: expected $BENCHMARK_SHA256, got $actual." >&2
        rm -f "$archive"
        exit 1
    fi

    mkdir -p "$BENCHMARK_ANNOTATIONS"
    tar -xzf "$archive" -C "$BENCHMARK_ANNOTATIONS" --strip-components=1 chordlab
    rm -f "$archive"
    if ! find "$BENCHMARK_ANNOTATIONS" -type f -name '*.lab' -print -quit | grep -q .; then
        echo "Benchmark archive contained no .lab annotations." >&2
        exit 1
    fi
    echo "Benchmark annotations installed in $BENCHMARK_ANNOTATIONS."
}
install_benchmark

# Primary runnable benchmark: GuitarSet 1.1.0 (CC BY 4.0 audio + annotations).
# Opt-in because both Zenodo archives are large; SHA-256 verification and the
# JAMS/WAV pairing live in server/benchmark_v2.py (single source of truth).
# This block is additive: the Isophonics steps above are unchanged.
if [ "${REA_GUITARSET_DOWNLOAD:-0}" = "1" ]; then
    echo "Installing GuitarSet evaluation data (opt-in)..."
    if ! .venv/bin/python -c 'from server.benchmark_v2 import ensure_guitarset; ensure_guitarset()'; then
        echo "GuitarSet unavailable: download or SHA-256 verification failed." >&2
        echo "The v2 report will mark GuitarSet as blocked; rerun setup with network access." >&2
    fi
else
    echo "GuitarSet skipped (set REA_GUITARSET_DOWNLOAD=1 to download it)."
fi

echo "Setup complete. Run 'npm run dev' to start the backend (:8000) and frontend (:5173)."
