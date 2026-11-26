import numpy as np
import pytest
import soundfile as sf

from server.align import beat_grid, snap_segments
from server.recognizer import (
    TRANSITION_OTHER_PROBABILITY,
    TRANSITION_SELF_PROBABILITY,
    FramePrediction,
    decode_scores,
    predict_chords,
)
from server.theory import normalize_symbol

# librosa decimates high CQT octaves; its short-input n_fft warning is benign.
pytestmark = pytest.mark.filterwarnings(
    "ignore:n_fft=.* is too large for input signal of length=.*:UserWarning:librosa.core.constantq"
)

SAMPLE_RATE = 22050


@pytest.fixture
def silence_wav(tmp_path):
    path = tmp_path / "silence.wav"
    sf.write(path, np.zeros(2 * SAMPLE_RATE, dtype="float32"), SAMPLE_RATE)
    return path


def test_silence_produces_no_chord_segments(silence_wav):
    assert snap_segments(predict_chords(silence_wav), beat_grid(silence_wav)) == []


def test_predict_chords_on_silence_is_empty(silence_wav):
    assert predict_chords(silence_wav) == []


def test_c_major_tone_is_recognized(tmp_path):
    times = np.arange(2 * SAMPLE_RATE) / SAMPLE_RATE
    tones = sum(np.sin(2 * np.pi * freq * times) for freq in (261.63, 329.63, 392.0))
    audio = (0.2 * tones / 3).astype("float32")
    path = tmp_path / "c-major.wav"
    sf.write(path, audio, SAMPLE_RATE)

    frames = predict_chords(path)

    assert frames
    assert any(frame.symbol == "C" for frame in frames)
    assert all(frame.symbol == normalize_symbol(frame.symbol) for frame in frames)
    assert all(0.0 <= frame.confidence <= 1.0 for frame in frames)


def test_transition_constant_is_a_strong_self_prior():
    assert TRANSITION_SELF_PROBABILITY == pytest.approx(0.95)
    # 121 states: N plus 12 roots x 10 qualities; the remaining mass is uniform.
    assert (1 - TRANSITION_SELF_PROBABILITY) == pytest.approx(
        120 * TRANSITION_OTHER_PROBABILITY
    )


def test_viterbi_collapses_alternating_jitter_into_one_run():
    scores = np.zeros((60, 3), dtype=float)
    for frame in range(len(scores)):
        leader, follower = (0, 1) if frame % 2 == 0 else (1, 0)
        scores[frame, leader] = 0.60
        scores[frame, follower] = 0.58

    raw_path = scores.argmax(axis=1)
    decoded = decode_scores(scores)

    assert len(set(raw_path.tolist())) == 2  # raw argmax flips on every frame
    assert len(set(decoded.tolist())) == 1  # the prior keeps a single chord
    assert decoded.tolist() == [decoded[0]] * 60


def test_viterbi_still_follows_a_sustained_change():
    scores = np.zeros((40, 2), dtype=float)
    scores[:20, 0] = 0.9
    scores[:20, 1] = 0.2
    scores[20:, 0] = 0.2
    scores[20:, 1] = 0.9

    decoded = decode_scores(scores)

    assert set(decoded[:20].tolist()) == {0}
    assert set(decoded[20:].tolist()) == {1}
