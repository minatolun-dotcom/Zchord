"""Generate golden fixtures for the browser-only analysis port."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server.beats import estimate_beats
from server.decoder import FrameLabel
from server.learned_features import build_features
from server.simplify import CANONICAL_ROOTS, SIMPLIFIED_QUALITIES
from server.learned_model import build_model, predict_symbols
from server.segments import build_segments
from server.tuning import TuningConfig


def fixture(wav: Path, name: str, model, args, mel, window) -> dict:
    audio, rate = sf.read(wav, dtype="float32", always_2d=True)
    mono = audio.mean(axis=1)
    if rate != 16000:
        import librosa

        mono = librosa.resample(mono, orig_sr=rate, target_sr=16000)
    features = build_features(mono[: 16000 * 30], args, mel, window)
    symbols = predict_symbols(model, features)
    step = 8 * 256 / 16000
    labels = [
        FrameLabel(index * step, symbol, None, 0.0)
        for index, symbol in enumerate(symbols)
    ]
    beats = estimate_beats(wav, "plp")
    segments = build_segments(labels, beats, TuningConfig())
    return {
        "beats": beats,
        "featuresShape": list(features.shape),
        "featureStats": {
            "mean": float(np.mean(features)),
            "std": float(np.std(features)),
            "min": float(np.min(features)),
            "max": float(np.max(features)),
        },
        "firstStep": features[0, 0].astype(float).tolist(),
        "symbols": symbols,
        "segments": [
            {"start": round(segment.start, 3), "end": round(segment.end, 3), "chord": segment.chord}
            for segment in segments
        ],
    }


def main() -> None:
    import torch

    args = json.loads((ROOT / "data/models/learned_args.json").read_text())
    mel = np.load(ROOT / "data/models/learned_mel.npy")
    window = np.load(ROOT / "data/models/learned_window.npy")
    model = build_model()
    model.load_state_dict(
        torch.load(ROOT / "data/models/learned.pt", map_location="cpu", weights_only=True)
    )
    model.eval()

    synthetic = Path("/tmp/opencode/browser-golden-tone.wav")
    t = np.arange(16000 * 3) / 16000
    tone = 0.3 * np.sin(2 * np.pi * 261.63 * t)
    sf.write(synthetic, tone, 16000)

    guitarset = sorted((ROOT / "data/guitarset/audio_mono-mic").glob("*.wav"))[0]
    vocabulary = [root + quality for root in CANONICAL_ROOTS for quality in SIMPLIFIED_QUALITIES] + ["N"]
    golden = {
        "vocabulary": vocabulary,
        "synthetic": fixture(synthetic, "synthetic", model, args, mel, window),
        "guitarset": fixture(guitarset, "guitarset", model, args, mel, window),
    }
    output = ROOT / "tests/fixtures/browser-golden.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(golden))
    print(f"wrote {output}: {len(golden['synthetic']['symbols'])} + {len(golden['guitarset']['symbols'])} steps")


if __name__ == "__main__":
    main()
