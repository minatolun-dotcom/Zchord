"""Opt-in engine backed by a locally trained chord model."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

from server.beats import BEAT_METHOD, estimate_beats
from server.config import ROOT
from server.decoder import FrameLabel
from server.learned_features import build_features
from server.learned_model import build_model, predict_symbols
from server.recognizer import SAMPLE_RATE, load_audio
from server.schemas import AnalysisResult
from server.segments import build_segments
from server.tuning import TuningConfig

CHECKPOINT_ENV = "ZCHORD_LEARNED_CHECKPOINT"
ARGS_ENV = "ZCHORD_LEARNED_ARGS"
MEL_ENV = "ZCHORD_LEARNED_MEL"
WINDOW_ENV = "ZCHORD_LEARNED_WINDOW"
DEFAULT_CHECKPOINT = ROOT / "data" / "models" / "learned.pt"
DEFAULT_ARGS = ROOT / "data" / "models" / "learned_args.json"
DEFAULT_MEL = ROOT / "data" / "models" / "learned_mel.npy"
DEFAULT_WINDOW = ROOT / "data" / "models" / "learned_window.npy"


def _checkpoint_path() -> Path:
    return Path(os.environ.get(CHECKPOINT_ENV, "") or str(DEFAULT_CHECKPOINT))


def _feature_paths() -> tuple[Path, Path, Path]:
    return (
        Path(os.environ.get(ARGS_ENV, "") or str(DEFAULT_ARGS)),
        Path(os.environ.get(MEL_ENV, "") or str(DEFAULT_MEL)),
        Path(os.environ.get(WINDOW_ENV, "") or str(DEFAULT_WINDOW)),
    )


class LearnedEngine:
    name = "learned"
    engine_version = "learned-1"

    def analyze(self, wav_path: Path) -> AnalysisResult:
        import torch

        checkpoint_path = _checkpoint_path()
        if not checkpoint_path.is_file():
            raise FileNotFoundError(
                f"learned checkpoint missing at {checkpoint_path}; "
                f"set {CHECKPOINT_ENV} or train one with scripts/train_learned.py"
            )
        args_path, mel_path, window_path = _feature_paths()
        for path in (args_path, mel_path, window_path):
            if not path.is_file():
                raise FileNotFoundError(f"learned feature metadata missing at {path}")

        args = json.loads(args_path.read_text(encoding="utf-8"))
        mel_filter = np.load(mel_path, allow_pickle=False)
        window = np.load(window_path, allow_pickle=False)
        audio = load_audio(Path(wav_path))
        if SAMPLE_RATE != int(args.get("resample_freq", 16000)):
            import librosa

            audio = librosa.resample(
                audio, orig_sr=SAMPLE_RATE, target_sr=int(args["resample_freq"])
            )
        features = build_features(audio, args, mel_filter, window)
        model = build_model()
        model.load_state_dict(
            torch.load(checkpoint_path, map_location="cpu", weights_only=True)
        )
        symbols = predict_symbols(model, features)
        step = (
            int(args.get("group_hop_frame_number", 8))
            * int(args.get("mel_hop_length", 256))
            / int(args.get("resample_freq", 16000))
        )
        # No calibrated confidence is available from argmax decoding; use the
        # repo's neutral no-evidence floor rather than inventing a score.
        labels = [
            FrameLabel(index * step, symbol, None, 0.0)
            for index, symbol in enumerate(symbols)
        ]
        beats = estimate_beats(Path(wav_path), BEAT_METHOD)
        segments = build_segments(labels, beats, TuningConfig())
        return AnalysisResult(
            segments=segments,
            instrument="guitar",
            model="learned",
            bpm=None,
            engine=self.name,
            engine_version=self.engine_version,
        )
