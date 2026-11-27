"""Tests for the opt-in BTC engine (Task 2)."""

from pathlib import Path

import numpy as np
import pytest

from server.btc_engine import BTC_REFERENCE_PREDICTION_OPTIONS, BTCEngine
from server.schemas import AnalysisResult

BTC_FRAME_DURATION_S = 2048 / 22050


def test_btc_engine_requires_checkpoint(monkeypatch, tmp_path):
    monkeypatch.setattr("server.btc_inference.ZCHORD_BTC_CHECKPOINT", str(tmp_path / "missing-checkpoint.pt"))
    engine = BTCEngine()

    with pytest.raises(FileNotFoundError, match="missing-checkpoint.pt"):
        engine.analyze(tmp_path / "audio.wav")


def test_btc_engine_handles_empty_features(monkeypatch, tmp_path):
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")

    monkeypatch.setattr("server.btc_inference.load_btc_model", lambda: (object(), np.zeros(144, dtype=np.float32), np.ones(144, dtype=np.float32)))
    monkeypatch.setattr("server.btc_inference.compute_btc_features", lambda _path: (np.zeros((0, 144), dtype=np.float32), BTC_FRAME_DURATION_S))
    monkeypatch.setattr("server.btc_inference.predict_sliding_windows", lambda *args, **kwargs: np.array([], dtype=np.int64))
    monkeypatch.setattr("server.align.beat_grid", lambda _path: [])

    result = BTCEngine().analyze(wav)

    assert isinstance(result, AnalysisResult)
    assert result.segments == []
    assert result.bpm is None


def test_btc_engine_uses_pinned_reference_inference_options(monkeypatch, tmp_path):
    """BTC must not fall back to non-overlapping, unsmoothed argmax chunks."""
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")
    calls: list[dict] = []

    def fake_predict(model, features, mean, std, **kwargs):
        calls.append(kwargs)
        return np.ones(2, dtype=np.int64)

    monkeypatch.setattr("server.btc_inference.load_btc_model", lambda: (object(), np.zeros(144, dtype=np.float32), np.ones(144, dtype=np.float32)))
    monkeypatch.setattr("server.btc_inference.compute_btc_features", lambda _path: (np.zeros((2, 144), dtype=np.float32), BTC_FRAME_DURATION_S))
    monkeypatch.setattr("server.btc_inference.predict_sliding_windows", fake_predict)
    monkeypatch.setattr("server.align.beat_grid", lambda _path: [])
    monkeypatch.setattr("server.btc_engine._frame_margins", lambda model, features, mean, std: np.full(2, 0.5, dtype=np.float32))

    BTCEngine().analyze(wav)

    assert len(calls) == 1
    assert calls[0] == BTC_REFERENCE_PREDICTION_OPTIONS
    assert calls[0]["use_overlap"] is True
    assert calls[0]["overlap_ratio"] == 0.5
    assert calls[0]["smooth_logits"] is True
    assert calls[0]["use_gaussian"] is True
    assert calls[0]["smooth_predictions"] is True
    assert calls[0]["kernel_size"] == 9


def test_btc_engine_maps_frames_to_segments(monkeypatch, tmp_path):
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")

    monkeypatch.setattr("server.btc_inference.load_btc_model", lambda: (object(), np.zeros(144, dtype=np.float32), np.ones(144, dtype=np.float32)))
    monkeypatch.setattr("server.btc_inference.compute_btc_features", lambda _path: (np.zeros((12, 144), dtype=np.float32), BTC_FRAME_DURATION_S))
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
    assert segment.end == pytest.approx(12 * BTC_FRAME_DURATION_S)
    assert 0.0 <= segment.start < segment.end
    assert 0.0 <= segment.confidence <= 1.0


def test_btc_engine_sets_key_and_key_regions_from_key_regions(monkeypatch, tmp_path):
    """BTC stores the key and its key regions from the chroma key stage."""
    import numpy as np

    from server.features import FeatureSet
    from server.key import KeyRegion

    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")
    region = KeyRegion(start=0.0, end=2.0, key="C", confidence=0.5)
    monkeypatch.setattr(
        "server.btc_inference.load_btc_model",
        lambda: (object(), np.zeros(144, dtype=np.float32), np.ones(144, dtype=np.float32)),
    )
    monkeypatch.setattr(
        "server.btc_inference.compute_btc_features",
        lambda _path: (np.zeros((0, 144), dtype=np.float32), BTC_FRAME_DURATION_S),
    )
    monkeypatch.setattr(
        "server.btc_inference.predict_sliding_windows",
        lambda *args, **kwargs: np.array([], dtype=np.int64),
    )
    monkeypatch.setattr("server.align.beat_grid", lambda _path: [])
    monkeypatch.setattr(
        "server.features.compute_features",
        lambda _path, _config: FeatureSet(
            chroma=np.zeros((12, 0), dtype=float),
            bass_chroma=np.zeros((12, 0), dtype=float),
            times=np.zeros(0),
            tuning_cents=0.0,
            harmonic_change=np.zeros(0),
        ),
    )
    monkeypatch.setattr(
        "server.key.estimate_key_regions",
        lambda _features, _config: [region],
    )

    result = BTCEngine().analyze(wav)

    assert result.key == "C"
    assert result.key_regions == [region]


def test_btc_engine_leaves_key_and_key_regions_null_without_evidence(monkeypatch, tmp_path):
    """An unreadable key stage leaves key and key_regions unset, not fabricated."""
    import numpy as np

    from server.features import FeatureSet

    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")

    def _raising(_features, _config):
        raise RuntimeError("stubbed key stage unavailable")

    monkeypatch.setattr(
        "server.btc_inference.load_btc_model",
        lambda: (object(), np.zeros(144, dtype=np.float32), np.ones(144, dtype=np.float32)),
    )
    monkeypatch.setattr(
        "server.btc_inference.compute_btc_features",
        lambda _path: (np.zeros((0, 144), dtype=np.float32), BTC_FRAME_DURATION_S),
    )
    monkeypatch.setattr(
        "server.btc_inference.predict_sliding_windows",
        lambda *args, **kwargs: np.array([], dtype=np.int64),
    )
    monkeypatch.setattr("server.align.beat_grid", lambda _path: [])
    monkeypatch.setattr(
        "server.features.compute_features",
        lambda _path, _config: FeatureSet(
            chroma=np.zeros((12, 0), dtype=float),
            bass_chroma=np.zeros((12, 0), dtype=float),
            times=np.zeros(0),
            tuning_cents=0.0,
            harmonic_change=np.zeros(0),
        ),
    )
    monkeypatch.setattr("server.key.estimate_key_regions", _raising)

    result = BTCEngine().analyze(wav)

    assert result.key is None
    assert result.key_regions is None
