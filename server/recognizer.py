"""Frame-level chord recognition from a monophonic WAV file.

CQT chroma is compared against a template for every supported root/quality.
Frame scores are decoded with a Viterbi transition prior so a plausible chord
does not flip to another plausible chord every 10 ms. Frames with no audible
energy are dropped entirely, and quiet frames are forced to ``N``.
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
_MIN_SCORE = 1e-6

# A strong self-transition prior is the spec's "Viterbi transition prior":
# every other state receives an equal share of the remaining probability.
TRANSITION_SELF_PROBABILITY = 0.95
# Emission score given to the N state on frames with audible energy. It is
# deliberately low so N is only chosen for genuinely quiet passages.
NO_CHORD_SCORE = 0.01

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
_SYMBOLS = ("N", *(symbol for symbol, _ in _TEMPLATES))
_NUM_STATES = len(_SYMBOLS)
TRANSITION_OTHER_PROBABILITY = (1.0 - TRANSITION_SELF_PROBABILITY) / (_NUM_STATES - 1)
_TEMPLATE_MATRIX = np.stack([template for _, template in _TEMPLATES])
_LOG_SELF = np.log(TRANSITION_SELF_PROBABILITY)
_LOG_OTHER = np.log(TRANSITION_OTHER_PROBABILITY)


def decode_scores(scores: np.ndarray) -> np.ndarray:
    """Viterbi-decode a ``(frames, states)`` matrix of non-negative scores.

    Emissions are log scores, zero means "impossible", and transitions use
    ``TRANSITION_SELF_PROBABILITY`` for a self-loop plus a uniform share of the
    remainder for every other state. The recurrence walks frames in order (the
    Viterbi path is sequential), but every frame's state comparison is a single
    vectorized NumPy operation: O(frames × states) work, never a Python loop
    over the frames × states × states transition matrix.
    """
    scores = np.asarray(scores, dtype=float)
    if scores.ndim != 2:
        raise ValueError("scores must be a 2-D (frames, states) array")
    frames, states = scores.shape
    if frames == 0:
        return np.empty(0, dtype=int)
    if states == 1:
        return np.zeros(frames, dtype=int)

    log_emissions = np.where(
        scores > 0,
        np.log(np.maximum(scores, _MIN_SCORE)),
        -np.inf,
    )
    delta = np.empty_like(log_emissions)
    back = np.empty((frames, states), dtype=np.int16)
    state_axis = np.arange(states, dtype=np.int16)
    delta[0] = log_emissions[0] - np.log(states)
    for frame in range(1, frames):
        previous = delta[frame - 1]
        stay = previous + _LOG_SELF
        best_value = float(previous.max()) + _LOG_OTHER
        best_state = np.int16(previous.argmax())
        changed = best_value > stay
        back[frame] = np.where(changed, best_state, state_axis)
        delta[frame] = log_emissions[frame] + np.maximum(stay, best_value)

    path = np.empty(frames, dtype=np.int16)
    path[-1] = int(delta[-1].argmax())
    for frame in range(frames - 1, 0, -1):
        path[frame - 1] = back[frame, path[frame]]
    return path.astype(int, copy=False)


def compute_chroma(audio: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return the CQT chroma and its frame times for one mono audio signal."""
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
    times = np.arange(chroma.shape[1]) * FRAME_DURATION_S
    return chroma, times


def predict_chords(
    wav_path: Path,
    chroma: np.ndarray | None = None,
    times: np.ndarray | None = None,
) -> list[FramePrediction]:
    """Return one prediction per 10 ms CQT frame with detectable energy."""
    if chroma is None or times is None:
        chroma, times = compute_chroma(load_audio(wav_path))

    energy = chroma.sum(axis=0)
    keep = energy > _MIN_ENERGY  # no audio at all: emit no frame
    if not np.any(keep):
        return []
    kept_chroma = chroma[:, keep]
    kept_energy = energy[keep]
    times = times[keep]

    norms = np.maximum(np.linalg.norm(kept_chroma, axis=0), _MIN_ENERGY)
    similarities = (_TEMPLATE_MATRIX @ kept_chroma) / norms  # (symbols, frames)

    quiet = kept_energy < NO_CHORD_ENERGY_THRESHOLD
    scores = np.empty((int(keep.sum()), _NUM_STATES), dtype=float)
    scores[:, 0] = np.where(quiet, 1.0, NO_CHORD_SCORE)
    scores[:, 1:] = np.where(quiet[:, None], 0.0, similarities.T)
    states = decode_scores(scores)

    chord_index = np.maximum(states - 1, 0)
    chord_confidence = np.take_along_axis(
        similarities.T, chord_index[:, None], axis=1
    ).ravel()
    confidence = np.where(
        states == 0,
        np.clip(1.0 - kept_energy / NO_CHORD_ENERGY_THRESHOLD, 0.0, 1.0),
        np.clip(chord_confidence, 0.0, 1.0),
    )
    return [
        FramePrediction(
            time=float(time),
            symbol=_SYMBOLS[int(state)],
            confidence=float(value),
        )
        for time, state, value in zip(times, states, confidence)
    ]
