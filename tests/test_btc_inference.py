"""Tests for the vendored BTC inference helpers (Task 1)."""

from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
import torch

from server.btc_inference import (
    FRAME_DURATION_S,
    N_BINS,
    compute_btc_features,
    idx_to_symbol,
    load_btc_model,
    majority_filter,
    predict_sliding_windows,
)

SAMPLE_RATE = 22050
HOP_LENGTH = 2048
# librosa 1.x CQT uses an internal STFT size of 512; a 2.0 s signal at 22050 Hz
# with hop 2048 therefore yields 1 + (44100 - 512) // 2048 == 22 frames.
EXPECTED_FRAMES = 22


def _write_tiny_wav(tmp_path: Path, duration_s: float = 2.0) -> Path:
    """Write a tiny mono float32 WAV at the recognizer's sample rate."""
    times = np.arange(int(duration_s * SAMPLE_RATE)) / SAMPLE_RATE
    tone = np.sin(2 * np.pi * 220.0 * times)
    audio = (0.2 * tone).astype(np.float32)
    path = tmp_path / "tiny.wav"
    sf.write(path, audio, SAMPLE_RATE)
    return path


class _StubModel:
    """Window classifier stub: each ``predict`` call gets the next window's class."""

    def __init__(self, classes):
        self._classes = list(classes)
        self._cursor = 0

    def parameters(self):
        return iter([torch.zeros(1)])

    def eval(self):
        return self

    def predict(self, x, per_frame=True, smooth=False, kernel_size=9, use_gaussian=False):
        cls = self._classes[self._cursor]
        self._cursor += 1
        batch, seq_len, _ = x.shape
        return torch.full((batch, seq_len), float(cls), dtype=torch.float32)


# --- compute_btc_features -------------------------------------------------
def test_compute_btc_features_returns_log_cqt_matrix(tmp_path):
    wav = _write_tiny_wav(tmp_path)
    features, frame_duration = compute_btc_features(wav)

    assert features.shape == (EXPECTED_FRAMES, N_BINS)
    assert features.dtype == np.float32
    assert frame_duration == pytest.approx(HOP_LENGTH / SAMPLE_RATE)
    assert FRAME_DURATION_S == pytest.approx(HOP_LENGTH / SAMPLE_RATE)


# --- idx_to_symbol --------------------------------------------------------
def test_idx_to_symbol_maps_reference_vocabulary():
    assert idx_to_symbol(168) == "X"
    assert idx_to_symbol(169) == "N"
    # The brief expected idx_to_symbol(0) == "C" and idx_to_symbol(13) == "C:min";
    # the reference vocabulary (idx2voca_chord / checkpoint idx_to_chord) instead
    # starts each root's quality list at minor, so index 0 is "C:min" and the bare
    # major chord is index 1.  The reference spelling wins; see the task report.
    assert idx_to_symbol(0) == "C:min"
    assert idx_to_symbol(1) == "C"
    assert idx_to_symbol(13) == "C:sus4"


# --- majority_filter ------------------------------------------------------
def test_majority_filter_returns_most_common_center():
    filtered = majority_filter(np.array([0, 1, 0, 0, 0], dtype=np.int64), 3)
    assert filtered.shape == (5,)
    assert filtered.tolist() == [0, 0, 0, 0, 0]


# --- predict_sliding_windows ----------------------------------------------
def test_predict_sliding_windows_returns_one_index_per_frame_and_votes():
    features = np.zeros((6, 144), dtype=np.float32)
    model = _StubModel([0, 1, 1])  # windows starting at frames 0, 2, 4

    predictions = predict_sliding_windows(
        model,
        features,
        mean=np.zeros(144, dtype=np.float32),
        std=np.ones(144, dtype=np.float32),
        seq_len=4,
        overlap_ratio=0.5,
    )

    assert predictions.shape == (6,)
    assert predictions.dtype == np.int64
    # One index per input frame.
    assert predictions.shape[0] == features.shape[0]
    # Frames covered by a single window that voted class 0 keep class 0.
    assert int(predictions[0]) == 0
    assert int(predictions[1]) == 0
    # Frames covered by two overlapping windows that both voted class 1: the
    # accumulated votes decide, and class 1 wins.
    assert int(predictions[4]) == 1
    assert int(predictions[5]) == 1


def test_predict_sliding_windows_empty_features():
    predictions = predict_sliding_windows(
        _StubModel([0]),
        np.zeros((0, 144), dtype=np.float32),
        mean=np.zeros(144, dtype=np.float32),
        std=np.ones(144, dtype=np.float32),
    )
    assert predictions.shape == (0,)


# --- load_btc_model --------------------------------------------------------
def test_load_btc_model_missing_checkpoint_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="missing-checkpoint.pt"):
        load_btc_model(tmp_path / "missing-checkpoint.pt")
