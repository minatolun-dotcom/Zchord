"""Tests for the opt-in BTC engine (Task 2)."""

from pathlib import Path

import numpy as np
import pytest

from server.btc_engine import BTCEngine
from server.schemas import AnalysisResult

FRAME_DURATION_S = 2048 / 22050


def test_btc_engine_requires_checkpoint(monkeypatch, tmp_path):
    monkeypatch.setattr("server.btc_inference.ZCHORD_BTC_CHECKPOINT", str(tmp_path / "missing-checkpoint.pt"))
    engine = BTCEngine()

    with pytest.raises(FileNotFoundError, match="missing-checkpoint.pt"):
        engine.analyze(tmp_path / "audio.wav")


def test_btc_engine_handles_empty_features(monkeypatch, tmp_path):
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")

    monkeypatch.setattr("server.btc_inference.load_btc_model", lambda: (object(), np.zeros(144, dtype=np.float32), np.ones(144, dtype=np.float32)))
    monkeypatch.setattr("server.btc_inference.compute_btc_features", lambda _path: (np.zeros((0, 144), dtype=np.float32), FRAME_DURATION_S))
    monkeypatch.setattr("server.btc_inference.predict_sliding_windows", lambda *args, **kwargs: np.array([], dtype=np.int64))
    monkeypatch.setattr("server.align.beat_grid", lambda _path: [])

    result = BTCEngine().analyze(wav)

    assert isinstance(result, AnalysisResult)
    assert result.segments == []
    assert result.bpm is None


def test_btc_engine_maps_frames_to_segments(monkeypatch, tmp_path):
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")

    monkeypatch.setattr("server.btc_inference.load_btc_model", lambda: (object(), np.zeros(144, dtype=np.float32), np.ones(144, dtype=np.float32)))
    monkeypatch.setattr("server.btc_inference.compute_btc_features", lambda _path: (np.zeros((12, 144), dtype=np.float32), FRAME_DURATION_S))
    # Twelve frames of one class: class index 1 is the bare major "C".
    monkeypatch.setattr("server.btc_inference.predict_sliding_windows", lambda *args, **kwargs: np.ones(12, dtype=np.int64))
    monkeypatch.setattr("server.align.beat_grid", lambda _path: [])
    monkeypatch.setattr("server.btc_engine._frame_margins", lambda model, features, mean, std: np.full(12, 0.5, dtype=np.float32))

    result = BTCEngine().analyze(wav)

    assert result.engine == "btc"
    assert result.engine_version == "btc-sl-1"
    assert len(result.segments) == 1
    segment = result.segments[0]
    assert segment.chord == "C"
    # The segment must end on the BTC frame grid: one segment over 12 frames.
    assert segment.start == pytest.approx(0.0)
    assert segment.end == pytest.approx(12 * FRAME_DURATION_S)
    assert 0.0 <= segment.start < segment.end
    assert 0.0 <= segment.confidence <= 1.0
