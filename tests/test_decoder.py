"""Contract tests for the key-aware Viterbi chord decoder."""

import numpy as np

from server.decoder import FrameLabel, decode
from server.features import FeatureSet
from server.key import KeyRegion
from server.tuning import TuningConfig


def test_decoder_prefers_diatonic_chord():
    frames = np.tile(np.eye(12)[0], (20, 1))
    regions = [KeyRegion(0.0, 1.0, "C", 0.9)]
    labels = decode(frames, regions, TuningConfig())
    assert labels[0].symbol == "C"


def test_key_prior_favours_diatonic_chord_over_borrowed():
    # A D major chroma (D/F#/A) is borrowed in C major; D minor (D/F/A) is the
    # diatonic ii chord and shares two of the three observed tones. The key
    # prior should select Dm in C major, while the plain emission winner is D.
    frames = np.tile(np.eye(12)[[2, 6, 9]].sum(axis=0), (20, 1))
    c_major = decode(frames, [KeyRegion(0.0, 1.0, "C", 0.9)], TuningConfig())
    no_regions = decode(frames, [], TuningConfig())
    assert c_major[0].symbol == "Dm"
    assert no_regions[0].symbol == "D"


def test_decoder_viterbi_suppresses_a_single_frame_change():
    frames = np.tile(np.eye(12)[[0, 4, 7]].sum(axis=0), (20, 1))
    frames[10] = np.eye(12)[[7, 11, 2]].sum(axis=0)
    labels = decode(frames, [KeyRegion(0.0, 1.0, "C", 0.9)], TuningConfig())
    assert {label.symbol for label in labels} == {"C"}


def test_bass_is_emitted_only_in_advanced_mode():
    chroma = np.tile(np.eye(12)[[0, 4, 7]].sum(axis=0), (12, 1)).T
    bass_chroma = np.zeros_like(chroma)
    bass_chroma[4, :] = 1.0  # the bass plays E: a first inversion
    times = np.arange(12) * 0.01
    features = FeatureSet(chroma, bass_chroma, times, 0.0, np.zeros(12))
    regions = [KeyRegion(0.0, 1.0, "C", 0.9)]

    advanced = decode(features, regions, TuningConfig(vocabulary_mode="advanced"))
    simple = decode(features, regions, TuningConfig(vocabulary_mode="intermediate"))

    assert advanced[0].bass == "E"
    assert advanced[0].symbol.startswith("C")
    assert all(label.bass is None for label in simple)
    assert all("/" not in label.symbol for label in simple)


def test_decoder_marks_silence_as_n_with_bounded_confidence():
    frames = np.zeros((12, 12), dtype=float)
    labels = decode(frames, [], TuningConfig())
    assert len(labels) == 12
    assert {label.symbol for label in labels} == {"N"}
    for label in labels:
        assert 0.0 <= label.confidence <= 1.0
        assert np.isfinite(label.confidence)


def test_frame_labels_carry_feature_times():
    times = np.array([0.0, 0.01, 0.02])
    chroma = np.tile(np.eye(12)[0], (3, 1)).T
    features = FeatureSet(chroma, np.zeros_like(chroma), times, 0.0, np.zeros(3))
    labels = decode(features, [], TuningConfig())
    assert [label.time for label in labels] == list(times)
    assert all(isinstance(label, FrameLabel) for label in labels)
