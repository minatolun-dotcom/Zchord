import numpy as np
import pytest
import soundfile as sf

from server.align import beat_grid, snap_segments
from server.recognizer import FramePrediction, predict_chords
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
