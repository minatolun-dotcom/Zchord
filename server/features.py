"""NNLS-style chroma features for the v2 chord engine.

This is our own implementation of the published NNLS-chroma idea, built only
on librosa/SciPy/NumPy primitives.  A constant-Q magnitude spectrogram is
approximated as a non-negative combination of per-note harmonic templates;
the recovered note activations are folded to pitch classes for a mid chroma and
a bass chroma.  A frame-to-frame chroma distance gives a harmonic-change curve
that downstream boundary detection can use.

No GPL Vamp/Chordino code or external model weights are used.  HPSS is an
explicit opt-in prepass (off by default) and is plain librosa ISC code.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np
from scipy.optimize import nnls

from server.recognizer import HOP_LENGTH, SAMPLE_RATE, load_audio
from server.tuning import TuningConfig

# 36 bins/octave is librosa's native CQT resolution and folds cleanly to 12.
BINS_PER_OCTAVE = 36
FMIN = librosa.note_to_hz("C1")
N_BINS = 7 * BINS_PER_OCTAVE  # C1..C8

# Each note template carries this many harmonics with a geometric amplitude
# decay, so a played fundamental absorbs its own overtones instead of being
# mistaken for a stack of unrelated notes.
N_HARMONICS = 6
HARMONIC_DECAY = 0.6
GAUSSIAN_SIGMA_BINS = 0.5

FIRST_MIDI = 24  # C1, the lowest CQT bin
LAST_MIDI = 108  # C8, the highest CQT bin
BASS_MAX_MIDI = 55  # G3: bass chroma covers C1..G3, mid chroma covers G#3..C8

_MIN_ENERGY = 1e-12


@dataclass(frozen=True)
class FeatureSet:
    """Per-frame features shared by key, decoding and segmentation stages."""

    chroma: np.ndarray  # (12, frames) mid-register NNLS activations
    bass_chroma: np.ndarray  # (12, frames) low-register NNLS activations
    times: np.ndarray  # (frames,) frame start times in seconds
    tuning_cents: float  # estimated tuning offset in cents
    harmonic_change: np.ndarray  # (frames,) distance to previous chroma frame


def _harmonic_dictionary(bin_frequencies: np.ndarray) -> np.ndarray:
    """One unit-norm column per MIDI note in the CQT range.

    Column ``p`` puts a peak at the fundamental of note ``p`` and smaller peaks
    at its harmonics, weighted by a geometric decay.  A narrow Gaussian in bin
    space spreads each harmonic across neighbouring CQT bins, which keeps the
    dictionary robust to the quarter-tone tuning offset applied to the CQT.
    """
    notes = np.arange(FIRST_MIDI, LAST_MIDI + 1)
    dictionary = np.zeros((len(bin_frequencies), len(notes)), dtype=float)
    for column, midi in enumerate(notes):
        fundamental_hz = librosa.midi_to_hz(int(midi))
        for harmonic in range(1, N_HARMONICS + 1):
            distance_bins = BINS_PER_OCTAVE * np.log2(
                bin_frequencies / (harmonic * fundamental_hz)
            )
            response = np.exp(
                -0.5 * (distance_bins / GAUSSIAN_SIGMA_BINS) ** 2
            )
            dictionary[:, column] += (HARMONIC_DECAY ** (harmonic - 1)) * response
    norms = np.linalg.norm(dictionary, axis=0)
    dictionary /= np.maximum(norms, _MIN_ENERGY)
    return dictionary


def _estimate_tuning(audio: np.ndarray) -> float:
    """Estimate tuning in fractions of a semitone; silence is exactly in tune."""
    if not np.any(audio):
        return 0.0
    return float(librosa.estimate_tuning(y=audio, sr=SAMPLE_RATE))


def _harmonic_change(chroma: np.ndarray) -> np.ndarray:
    """Frame-to-frame L2 distance of L1-normalized chroma vectors."""
    change = np.zeros(chroma.shape[1], dtype=float)
    totals = np.maximum(chroma.sum(axis=0), _MIN_ENERGY)
    normalized = chroma / totals
    change[1:] = np.linalg.norm(np.diff(normalized, axis=1), axis=0)
    return change


def _nnls_batched(
    magnitudes: np.ndarray, dictionary: np.ndarray, iterations: int = 50
) -> np.ndarray:
    """Solve all frames at once with multiplicative non-negative updates."""
    gram = dictionary.T @ dictionary
    numerator = dictionary.T @ magnitudes
    activations = np.full(
        (dictionary.shape[1], magnitudes.shape[1]), 0.01, dtype=float
    )
    for _ in range(iterations):
        activations *= numerator / (gram @ activations + _MIN_ENERGY)
    return activations


def compute_features(
    wav_path: Path,
    config: TuningConfig,
    nnls_decimate: int = 1,
    solver: str = "batched",
) -> FeatureSet:
    """Extract tuning-compensated NNLS mid/bass chroma from a mono WAV.

    ``nnls_decimate`` runs NNLS on every Nth frame and interpolates the rest;
    the default of 1 keeps every existing caller bit-for-bit unchanged.
    """
    audio = load_audio(Path(wav_path))
    if config.hpss:
        # ISC-licensed librosa HPSS; only the harmonic component feeds the CQT.
        audio, _ = librosa.effects.hpss(audio)

    tuning = _estimate_tuning(audio)
    cqt = np.abs(
        librosa.cqt(
            y=audio,
            sr=SAMPLE_RATE,
            hop_length=HOP_LENGTH,
            fmin=FMIN,
            n_bins=N_BINS,
            bins_per_octave=BINS_PER_OCTAVE,
            tuning=tuning,
        )
    )
    bin_frequencies = librosa.cqt_frequencies(
        N_BINS, fmin=FMIN, bins_per_octave=BINS_PER_OCTAVE, tuning=tuning
    )
    dictionary = _harmonic_dictionary(bin_frequencies)

    # Drop any trailing frame whose start lies at or beyond the WAV's end.
    times = librosa.frames_to_time(
        np.arange(cqt.shape[1]), sr=SAMPLE_RATE, hop_length=HOP_LENGTH
    )
    duration = len(audio) / SAMPLE_RATE
    keep = times < duration
    times = times[keep]
    magnitudes = cqt[:, keep]

    frames = magnitudes.shape[1]
    factor = max(1, int(nnls_decimate))
    sampled = sorted(set(range(0, frames, factor)) | ({frames - 1} if frames else set()))
    sampled_magnitudes = magnitudes[:, sampled]
    if solver == "scipy":
        sampled_activations = np.zeros(
            (dictionary.shape[1], len(sampled)), dtype=float
        )
        for index in range(len(sampled)):
            sampled_activations[:, index], _ = nnls(
                dictionary, sampled_magnitudes[:, index]
            )
    elif solver == "batched":
        sampled_activations = _nnls_batched(sampled_magnitudes, dictionary)
    else:
        raise ValueError(f"unknown NNLS solver {solver!r}; expected scipy or batched")
    if factor > 1 and frames > 1:
        grid = np.arange(frames)
        activations = np.stack(
            [np.interp(grid, sampled, row) for row in sampled_activations]
        )
    else:
        activations = sampled_activations

    # Knob-controlled sparsity: discard activations well below the frame's peak.
    peak = activations.max(axis=0, keepdims=True)
    activations = np.where(
        activations < config.nnls_sparsity * peak, 0.0, activations
    )

    notes = np.arange(FIRST_MIDI, LAST_MIDI + 1)
    pitch_classes = notes % 12
    chroma = np.zeros((12, activations.shape[1]), dtype=float)
    bass_chroma = np.zeros_like(chroma)
    np.add.at(chroma, pitch_classes, activations)
    bass_mask = notes <= BASS_MAX_MIDI
    np.add.at(bass_chroma, pitch_classes[bass_mask], activations[bass_mask])

    return FeatureSet(
        chroma=chroma,
        bass_chroma=bass_chroma,
        times=times,
        tuning_cents=float(tuning * 100.0),
        harmonic_change=_harmonic_change(chroma),
    )
