"""Frame-level chord recognition from a monophonic WAV file.

CQT chroma is compared against a template for every supported root/quality;
the best matching display symbol becomes the frame's prediction. Frames with
no audible energy are dropped entirely, and quiet frames are labelled ``N``.
"""

from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

from server.theory import SUPPORTED_QUALITIES, chord_notes, normalize_symbol

SAMPLE_RATE = 22050
HOP_LENGTH = 220
FRAME_DURATION_S = HOP_LENGTH / SAMPLE_RATE
BINS_PER_OCTAVE = 36  # librosa's native chroma resolution; folds cleanly to 12
CQT_N_BINS = 7 * BINS_PER_OCTAVE

# Chroma energy (with ``norm=None``) below this level has no usable chord
# information; exact silence is dropped instead of becoming an ``N`` frame.
NO_CHORD_ENERGY_THRESHOLD = 0.05
_MIN_ENERGY = 1e-12

_ROOTS = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
_PITCH_CLASS = {note: index for index, note in enumerate(_ROOTS)}


@dataclass(frozen=True)
class FramePrediction:
    time: float
    symbol: str
    confidence: float


def load_audio(wav_path: Path) -> np.ndarray:
    """Read a WAV as mono float samples at the recognizer's sample rate."""
    data, sample_rate = sf.read(wav_path, dtype="float32", always_2d=True)
    audio = data.mean(axis=1)
    if sample_rate != SAMPLE_RATE:
        audio = librosa.resample(audio, orig_sr=sample_rate, target_sr=SAMPLE_RATE)
    return np.asarray(audio, dtype="float32")


def _templates() -> list[tuple[str, np.ndarray]]:
    """One unit-length chroma template per supported display symbol."""
    templates: list[tuple[str, np.ndarray]] = []
    for root in _ROOTS:
        for quality in SUPPORTED_QUALITIES:
            symbol = normalize_symbol(root + quality)
            tones = {_PITCH_CLASS[note] for note in chord_notes(symbol)}
            vector = np.zeros(12, dtype=float)
            for pitch_class in tones:
                vector[pitch_class] = 1.0
            templates.append((symbol, vector / np.linalg.norm(vector)))
    return templates


_TEMPLATES = _templates()


def predict_chords(wav_path: Path) -> list[FramePrediction]:
    """Return one prediction per 10 ms CQT frame with detectable energy."""
    audio = load_audio(wav_path)
    cqt = np.abs(
        librosa.cqt(
            y=audio,
            sr=SAMPLE_RATE,
            hop_length=HOP_LENGTH,
            n_bins=CQT_N_BINS,
            bins_per_octave=BINS_PER_OCTAVE,
        )
    )
    chroma = librosa.feature.chroma_cqt(
        C=cqt,
        sr=SAMPLE_RATE,
        hop_length=HOP_LENGTH,
        bins_per_octave=BINS_PER_OCTAVE,
        norm=None,
    )

    frames: list[FramePrediction] = []
    for index, frame_chroma in enumerate(chroma.T):
        energy = float(frame_chroma.sum())
        if energy <= _MIN_ENERGY:  # no audio at all: emit no frame
            continue
        if energy < NO_CHORD_ENERGY_THRESHOLD:
            frames.append(
                FramePrediction(
                    time=float(index * HOP_LENGTH / SAMPLE_RATE),
                    symbol="N",
                    confidence=1.0 - energy / NO_CHORD_ENERGY_THRESHOLD,
                )
            )
            continue

        norm = float(np.linalg.norm(frame_chroma))
        symbol, confidence = max(
            (
                (candidate, float(np.dot(frame_chroma, template) / norm))
                for candidate, template in _TEMPLATES
            ),
            key=lambda item: item[1],
        )
        confidence = min(1.0, max(0.0, confidence))
        frames.append(
            FramePrediction(
                time=float(index * HOP_LENGTH / SAMPLE_RATE),
                symbol=symbol,
                confidence=confidence,
            )
        )
    return frames
