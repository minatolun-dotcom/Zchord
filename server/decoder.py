"""Key-aware HMM/Viterbi decoding of NNLS chroma into chord frames.

The internal vocabulary is the full root x quality set from ``server.theory``
plus a no-chord state.  Emissions are cosine similarities against binary chord
templates; transitions use ``TuningConfig.self_transition`` for the self-loop
and an equal share of the remainder for every other state.  A soft key prior
discourages (but never forbids) borrowed chords in the active key region.  Bass
/slash variants are considered only in ``advanced`` vocabulary mode; other
modes emit no bass.  Confidence is a bounded normalized emission margin, not a
calibrated probability.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from server.features import FeatureSet
from server.key import KeyRegion, MAJOR_DEGREES, MINOR_DEGREES
from server.recognizer import FRAME_DURATION_S
from server.theory import INTERVALS, PITCH_NAMES, ROOT_PITCH, SUPPORTED_QUALITIES
from server.tuning import TuningConfig

NO_CHORD_SCORE = 0.01
NON_DIATONIC_FACTOR = 0.6
BASS_MATCH_FACTOR = 1.5
BASS_MISMATCH_FACTOR = 0.7
_MIN_SCORE = 1e-6
_MIN_ENERGY = 1e-8

_ROOTS = PITCH_NAMES
_ROOTS_BY_LENGTH = sorted(_ROOTS, key=len, reverse=True)  # "C#" before "C"
_CHORD_SYMBOLS = tuple(root + quality for root in _ROOTS for quality in SUPPORTED_QUALITIES)
_SYMBOLS = ("N", *_CHORD_SYMBOLS)
_NUM_STATES = len(_SYMBOLS)

_TEMPLATES = np.zeros((len(_CHORD_SYMBOLS), 12), dtype=float)
_CHORD_PCS: list[tuple[int, ...]] = []
_ROOT_PCS: list[int] = []
for index, symbol in enumerate(_CHORD_SYMBOLS):
    root_name = next(candidate for candidate in _ROOTS_BY_LENGTH if symbol.startswith(candidate))
    root_pc = ROOT_PITCH[root_name]
    quality = symbol[len(root_name) :]
    pcs = tuple(sorted({(root_pc + interval) % 12 for interval in INTERVALS[quality]}))
    _TEMPLATES[index, list(pcs)] = 1.0
    _CHORD_PCS.append(pcs)
    _ROOT_PCS.append(root_pc)
_TEMPLATES /= np.linalg.norm(_TEMPLATES, axis=1, keepdims=True)


@dataclass(frozen=True)
class FrameLabel:
    """One decoded frame: display symbol, optional bass note and match strength."""

    time: float
    symbol: str
    bass: str | None
    confidence: float


def _key_pcs(key: str) -> frozenset[int]:
    """Pitch classes of a key name such as ``C``, ``F#`` or ``Am``."""
    text = key.strip()
    minor = text.endswith("m")
    root_text = text[:-1] if minor else text
    root_text = root_text[:1].upper() + root_text[1:]
    if root_text not in ROOT_PITCH:
        return frozenset(range(12))  # unknown key: no chord is penalised
    tonic = ROOT_PITCH[root_text]
    degrees = MINOR_DEGREES if minor else MAJOR_DEGREES
    return frozenset((tonic + degree) % 12 for degree in degrees)


_NON_DIATONIC: dict[str, np.ndarray] = {}
for _key in tuple(f"{root}{suffix}" for root in _ROOTS for suffix in ("", "m")):
    scale = _key_pcs(_key)
    _NON_DIATONIC[_key] = np.array(
        [not set(pcs) <= scale for pcs in _CHORD_PCS], dtype=bool
    )


def _as_arrays(
    features: FeatureSet | np.ndarray,
) -> tuple[np.ndarray, np.ndarray | None, np.ndarray]:
    """Accept a FeatureSet or a plain (frames, 12)/(12, frames) chroma array."""
    if isinstance(features, FeatureSet):
        return (
            np.asarray(features.chroma, dtype=float),
            np.asarray(features.bass_chroma, dtype=float),
            np.asarray(features.times, dtype=float),
        )
    array = np.asarray(features, dtype=float)
    if array.ndim != 2:
        raise ValueError("chroma must be a 2-D array")
    if array.shape[1] == 12:
        frames = array.shape[0]
        chroma = array.T
    elif array.shape[0] == 12:
        frames = array.shape[1]
        chroma = array
    else:
        raise ValueError("chroma must have 12 pitch-class bins")
    return chroma, None, np.arange(frames, dtype=float) * FRAME_DURATION_S


def _viterbi(log_emissions: np.ndarray, config: TuningConfig) -> np.ndarray:
    """Viterbi path over (frames, states) log emissions, vectorised per frame."""
    frames, states = log_emissions.shape
    if frames == 0:
        return np.empty(0, dtype=int)
    if states == 1:
        return np.zeros(frames, dtype=int)

    log_self = np.log(config.self_transition)
    other = (1.0 - config.self_transition) / (states - 1)
    log_other = np.log(other) if other > 0.0 else -np.inf

    delta = np.empty_like(log_emissions)
    back = np.empty((frames, states), dtype=np.int16)
    state_axis = np.arange(states, dtype=np.int16)
    delta[0] = log_emissions[0]
    for frame in range(1, frames):
        previous = delta[frame - 1]
        stay = previous + log_self
        best_value = float(previous.max()) + log_other
        best_state = np.int16(previous.argmax())
        back[frame] = np.where(best_value > stay, best_state, state_axis)
        delta[frame] = log_emissions[frame] + np.maximum(stay, best_value)

    path = np.empty(frames, dtype=int)
    path[-1] = int(delta[-1].argmax())
    for frame in range(frames - 1, 0, -1):
        path[frame - 1] = back[frame, path[frame]]
    return path


def decode(
    features: FeatureSet | np.ndarray,
    regions: list[KeyRegion],
    config: TuningConfig,
) -> list[FrameLabel]:
    """Decode chroma frames into symbols with optional bass and match strength."""
    chroma, bass_chroma, times = _as_arrays(features)
    frames = chroma.shape[1]
    if frames == 0:
        return []

    energy = chroma.sum(axis=0)
    quiet = energy <= _MIN_ENERGY
    normalized = chroma / np.maximum(
        np.linalg.norm(chroma, axis=0, keepdims=True), _MIN_SCORE
    )
    similarities = (_TEMPLATES @ normalized).T  # (frames, chord states)

    log_emissions = np.full((frames, _NUM_STATES), -np.inf, dtype=float)
    log_emissions[:, 1:] = np.log(np.maximum(similarities, _MIN_SCORE))
    log_emissions[:, 0] = np.where(quiet, 0.0, np.log(NO_CHORD_SCORE))
    log_emissions[quiet, 1:] = -np.inf

    advanced = config.vocabulary_mode == "advanced"
    bass_valid = np.zeros(frames, dtype=bool)
    bass_pcs = np.zeros(frames, dtype=int)
    if advanced and bass_chroma is not None and bass_chroma.shape == chroma.shape:
        bass_valid = bass_chroma.sum(axis=0) > _MIN_ENERGY
        bass_pcs = bass_chroma.argmax(axis=0)
        bass_match = np.zeros((frames, len(_CHORD_SYMBOLS)), dtype=bool)
        for index, pcs in enumerate(_CHORD_PCS):
            bass_match[:, index] = np.isin(bass_pcs, pcs)
        bonus = np.where(
            bass_match, np.log(BASS_MATCH_FACTOR), np.log(BASS_MISMATCH_FACTOR)
        )
        log_emissions[:, 1:] += np.where(bass_valid[:, None], bonus, 0.0)

    for region in regions:
        active = (times >= region.start) & (times < region.end)
        if not active.any():
            continue
        penalty = np.log(NON_DIATONIC_FACTOR) * np.clip(region.confidence, 0.0, 1.0)
        outside = _NON_DIATONIC.get(region.key)
        if outside is not None:
            log_emissions[active, 1:] += np.where(outside, penalty, 0.0)

    path = _viterbi(log_emissions, config)

    # Quiet frames have -inf chord emissions; use a finite floor so the
    # margin computation stays well-defined without inventing a confidence.
    finite_floor = np.log(_MIN_SCORE) - 1.0
    safe_emissions = np.where(
        np.isfinite(log_emissions[:, 1:]), log_emissions[:, 1:], finite_floor
    )
    best_two = np.sort(safe_emissions, axis=1)[:, -2:]
    margin = np.clip(1.0 - np.exp(best_two[:, 0] - best_two[:, 1]), 0.0, 1.0)
    confidence = np.where(
        quiet,
        np.clip(1.0 - energy, 0.0, 1.0),
        np.clip(margin, 0.0, 1.0),
    )

    labels: list[FrameLabel] = []
    for frame, state in enumerate(path):
        if state == 0:
            labels.append(
                FrameLabel(float(times[frame]), "N", None, float(confidence[frame]))
            )
            continue
        chord_index = state - 1
        symbol = _CHORD_SYMBOLS[chord_index]
        bass: str | None = None
        if advanced and bass_valid[frame]:
            pcs = _CHORD_PCS[chord_index]
            chosen = max(pcs, key=lambda pc: bass_chroma[pc, frame])
            bass = PITCH_NAMES[chosen]
            if chosen != _ROOT_PCS[chord_index]:
                symbol = f"{symbol}/{bass}"
        labels.append(FrameLabel(float(times[frame]), symbol, bass, float(confidence[frame])))
    return labels
