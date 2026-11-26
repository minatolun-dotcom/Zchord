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

echo "Setup complete. Run 'npm run dev' to start the backend (:8000) and frontend (:5173)."
