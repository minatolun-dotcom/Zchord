"""Contract tests for the v2 feature extractor (tuning + NNLS chroma)."""

from dataclasses import fields
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from server.features import compute_features
from server.tuning import TuningConfig

# librosa decimates high CQT octaves; its short-input n_fft warning is benign.
pytestmark = pytest.mark.filterwarnings(
    "ignore:n_fft=.* is too large for input signal of length=.*:UserWarning:librosa.core.constantq"
)

SAMPLE_RATE = 22050
DURATION_S = 2.0


def _write_chord_wav(tmp_path, frequencies):
    """Write a two-second WAV containing an equal-amplitude sum of sines."""
    times = np.arange(int(DURATION_S * SAMPLE_RATE)) / SAMPLE_RATE
    tone = sum(np.sin(2 * np.pi * freq * times) for freq in frequencies)
    audio = (0.2 * tone / len(frequencies)).astype("float32")
    path = tmp_path / "chord.wav"
    sf.write(path, audio, SAMPLE_RATE)
    return path


def test_nnls_chroma_recovers_played_pitch_classes(tmp_path):
    wav = _write_chord_wav(tmp_path, [261.63, 329.63, 392.0])
    features = compute_features(wav, TuningConfig())
    assert features.chroma.shape[0] == 12
    assert features.chroma.shape[1] > 10
    assert features.chroma[:, features.chroma.sum(axis=0).argmax()].argmax() in {0, 4, 7}


def test_tuning_config_has_exact_versioned_knobs():
    config = TuningConfig()
    assert [field.name for field in fields(config)] == [
        "nnls_sparsity",
        "nnls_decimate",
        "min_duration_s",
        "self_transition",
        "beat_tolerance_s",
        "beat_snap_fraction",
        "meter_beats",
        "vocabulary_mode",
        "hpss",
        "version",
    ]
    assert config.nnls_sparsity == 0.05
    assert config.nnls_decimate == 2
    assert config.min_duration_s == 0.1
    assert config.self_transition == 0.95
    assert config.beat_tolerance_s == 0.12
    assert config.beat_snap_fraction == 0.25
    assert config.meter_beats == 4
    assert config.vocabulary_mode == "advanced"
    assert config.hpss is False
    assert config.version == 4


@pytest.mark.parametrize("factor", [2, 4, 16])
def test_decimation_keeps_feature_shapes_and_finite_values(tmp_path, factor):
    wav = _write_chord_wav(tmp_path, [261.63, 329.63, 392.0])
    full = compute_features(wav, TuningConfig(), nnls_decimate=1)
    fast = compute_features(wav, TuningConfig(), nnls_decimate=factor)
    assert fast.chroma.shape == full.chroma.shape
    assert fast.bass_chroma.shape == full.bass_chroma.shape
    assert fast.times.shape == full.times.shape
    assert np.isfinite(fast.chroma).all()
    # The final frame is always solved, never interpolated.
    np.testing.assert_allclose(fast.chroma[:, -1], full.chroma[:, -1])


def test_default_solver_is_batched(tmp_path):
    wav = _write_chord_wav(tmp_path, [261.63])
    default = compute_features(wav, TuningConfig())
    batched = compute_features(wav, TuningConfig(), solver="batched")
    np.testing.assert_allclose(default.chroma, batched.chroma)


def test_batched_solver_agrees_with_scipy_on_excerpt(tmp_path):
    wav = _write_chord_wav(tmp_path, [261.63, 329.63, 392.0])
    exact = compute_features(wav, TuningConfig(), solver="scipy")
    batched = compute_features(wav, TuningConfig(), solver="batched")
    assert batched.chroma.shape == exact.chroma.shape
    assert np.isfinite(batched.chroma).all()
    # A few activations land on opposite sides of the sparsity threshold;
    # allow that boundary difference while keeping the vectors aligned.
    np.testing.assert_allclose(batched.chroma, exact.chroma, atol=0.1)


def test_batched_solver_matches_scipy_on_real_guitarset_excerpt():
    wav = Path("data/guitarset/audio_mono-mic/00_BN1-129-Eb_comp_mic.wav")
    if not wav.is_file():
        pytest.skip("GuitarSet audio is not installed")
    config = TuningConfig(nnls_decimate=4)
    exact = compute_features(wav, config, solver="scipy")
    batched = compute_features(wav, config, solver="batched")
    assert batched.chroma.shape == exact.chroma.shape
    # 50 multiplicative-update iterations put a handful of activations on the
    # other side of the sparsity threshold; allow that boundary difference.
    np.testing.assert_allclose(batched.chroma, exact.chroma, atol=0.15)


def test_batched_solver_handles_short_and_silent_signals(tmp_path):
    silent = tmp_path / "silent.wav"
    sf.write(silent, np.zeros(2205, dtype="float32"), 22050)
    exact = compute_features(silent, TuningConfig(), solver="scipy")
    batched = compute_features(silent, TuningConfig(), solver="batched")
    assert batched.chroma.shape == exact.chroma.shape
    assert np.isfinite(batched.chroma).all()


def test_unknown_solver_is_rejected(tmp_path):
    wav = _write_chord_wav(tmp_path, [261.63])
    with pytest.raises(ValueError, match="solver"):
        compute_features(wav, TuningConfig(), solver="magic")


def test_feature_arrays_are_bounded_by_wav_duration(tmp_path):
    wav = _write_chord_wav(tmp_path, [261.63, 329.63, 392.0])
    features = compute_features(wav, TuningConfig())

    assert features.chroma.shape == features.bass_chroma.shape
    assert features.times.shape == (features.chroma.shape[1],)
    assert features.harmonic_change.shape == (features.chroma.shape[1],)
    assert features.times[0] == 0.0
    assert features.times[-1] < sf.info(wav).duration
    assert np.all(np.diff(features.times) > 0)
    assert features.harmonic_change[0] == 0.0
    assert np.all(features.harmonic_change >= 0.0)
    assert np.isfinite(features.tuning_cents)


def test_hpss_is_opt_in_and_default_is_off(tmp_path):
    wav = _write_chord_wav(tmp_path, [261.63, 329.63, 392.0])
    default = compute_features(wav, TuningConfig())
    explicit_off = compute_features(wav, TuningConfig(hpss=False))
    separated = compute_features(wav, TuningConfig(hpss=True))

    assert np.array_equal(default.chroma, explicit_off.chroma)
    assert separated.chroma.shape == default.chroma.shape
    assert separated.times.shape == default.times.shape
    # Opting in really runs the prepass; it changes the recovered activations.
    assert not np.array_equal(separated.chroma, default.chroma)
