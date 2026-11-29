"""Contract tests for local key estimation (Krumhansl-style profiles)."""

import numpy as np
import pytest
import soundfile as sf

from server.features import FeatureSet, compute_features
from server.key import KeyRegion, estimate_key_regions, estimate_key_regions_from_chroma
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


def test_estimate_key_regions_finds_c_major(tmp_path):
    features = compute_features(_write_chord_wav(tmp_path, [261.63, 329.63, 392.0]), TuningConfig())
    regions = estimate_key_regions(features, TuningConfig())
    assert regions and regions[0].key == "C"


def test_key_regions_cover_the_timeline_with_honest_confidence(tmp_path):
    features = compute_features(_write_chord_wav(tmp_path, [261.63, 329.63, 392.0]), TuningConfig())
    regions = estimate_key_regions(features, TuningConfig())

    assert regions[0].start == pytest.approx(0.0)
    assert regions[-1].end >= features.times[-1]
    for earlier, later in zip(regions, regions[1:]):
        assert earlier.end == pytest.approx(later.start)
    for region in regions:
        assert 0.0 <= region.confidence <= 1.0
        assert np.isfinite(region.confidence)


def test_key_regions_minimum_duration_merges_short_runs():
    # Two seconds of C followed by two seconds of F# major. The default 0.1 s
    # floor keeps the real change; a floor longer than the track merges it.
    chroma = np.zeros((12, 400), dtype=float)
    chroma[[0, 4, 7], :200] = 1.0
    chroma[[6, 10, 1], 200:] = 1.0
    times = np.arange(400) * 0.01
    features = FeatureSet(chroma, np.zeros_like(chroma), times, 0.0, np.zeros(400))

    regions = estimate_key_regions(features, TuningConfig())
    assert [region.key for region in regions] == ["C", "F#"]

    merged = estimate_key_regions(features, TuningConfig(min_duration_s=5.0))
    assert len(merged) == 1


def test_key_regions_from_chroma_matches_feature_path():
    chroma = np.zeros((12, 400), dtype=float)
    chroma[[0, 4, 7], :200] = 1.0
    chroma[[6, 10, 1], 200:] = 1.0
    times = np.arange(400) * 0.01
    features = FeatureSet(chroma, np.zeros_like(chroma), times, 0.0, np.zeros(400))
    assert estimate_key_regions_from_chroma(chroma, times, TuningConfig()) == estimate_key_regions(features, TuningConfig())
