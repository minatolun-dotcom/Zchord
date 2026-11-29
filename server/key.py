"""Local key estimation from NNLS chroma.

Each short window is scored against the 24 Krumhansl-Kessler major/minor probe
tone profiles by Pearson correlation.  The per-window correlations are smoothed
with a Viterbi path (a strong self-loop keeps a key stable), then adjacent
windows with the same key become regions.  Runs shorter than
``TuningConfig.min_duration_s`` are merged into their neighbour.  Region
confidence is the bounded correlation of the winning profile, never a claim of
probability.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from server.features import FeatureSet
from server.recognizer import FRAME_DURATION_S
from server.theory import PITCH_NAMES
from server.tuning import TuningConfig

# Krumhansl-Kessler probe-tone ratings, indexed by semitone above the tonic.
MAJOR_PROFILE = np.array(
    [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
)
MINOR_PROFILE = np.array(
    [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
)

MAJOR_DEGREES = (0, 2, 4, 5, 7, 9, 11)
MINOR_DEGREES = (0, 2, 3, 5, 7, 8, 10)

WINDOW_S = 0.3
HOP_S = 0.05
SELF_TRANSITION = 0.99
SHARPNESS = 4.0
_MIN_ENERGY = 1e-12

_KEYS = tuple(
    [PITCH_NAMES[tonic] for tonic in range(12)]
    + [PITCH_NAMES[tonic] + "m" for tonic in range(12)]
)
_PROFILES = np.stack(
    [np.roll(MAJOR_PROFILE, tonic) for tonic in range(12)]
    + [np.roll(MINOR_PROFILE, tonic) for tonic in range(12)]
)
_PROFILE_CENTRED = _PROFILES - _PROFILES.mean(axis=1, keepdims=True)
_PROFILE_NORMS = np.linalg.norm(_PROFILE_CENTRED, axis=1)
_LOG_SELF = np.log(SELF_TRANSITION)
_LOG_OTHER = np.log((1.0 - SELF_TRANSITION) / (len(_KEYS) - 1))


@dataclass(frozen=True)
class KeyRegion:
    """A time span with one locally stable key and its bounded match strength."""

    start: float
    end: float
    key: str
    confidence: float


def _correlations(energy: np.ndarray) -> np.ndarray:
    """Pearson correlation of one chroma vector with all 24 key profiles."""
    centred = energy - energy.mean()
    denominator = np.maximum(
        np.linalg.norm(centred) * _PROFILE_NORMS, _MIN_ENERGY
    )
    return (_PROFILE_CENTRED @ centred) / denominator


def _smooth(correlations: np.ndarray) -> np.ndarray:
    """Viterbi-smooth window key scores; return the key index per window."""
    windows, states = correlations.shape
    log_emissions = SHARPNESS * correlations
    delta = np.empty_like(log_emissions)
    back = np.empty((windows, states), dtype=np.int16)
    state_axis = np.arange(states, dtype=np.int16)
    delta[0] = log_emissions[0]
    for window in range(1, windows):
        previous = delta[window - 1]
        stay = previous + _LOG_SELF
        best_value = float(previous.max()) + _LOG_OTHER
        best_state = np.int16(previous.argmax())
        back[window] = np.where(best_value > stay, best_state, state_axis)
        delta[window] = log_emissions[window] + np.maximum(stay, best_value)

    path = np.empty(windows, dtype=int)
    path[-1] = int(delta[-1].argmax())
    for window in range(windows - 1, 0, -1):
        path[window - 1] = back[window, path[window]]
    return path


def _window_starts(frames: int, times: np.ndarray) -> tuple[list[int], int]:
    """Return window start frames and the window length in frames."""
    step = float(np.median(np.diff(times))) if frames > 1 else FRAME_DURATION_S
    if not np.isfinite(step) or step <= 0.0:
        step = FRAME_DURATION_S
    window = max(1, min(frames, int(round(WINDOW_S / step))))
    hop = max(1, int(round(HOP_S / step)))
    starts = list(range(0, frames - window + 1, hop))
    if not starts:
        starts = [0]
    if starts[-1] != frames - window:
        starts.append(frames - window)
    return starts, window


def estimate_key_regions_from_chroma(
    chroma_array: np.ndarray, times_array: np.ndarray, config: TuningConfig
) -> list[KeyRegion]:
    """Return successive key regions from a chroma array and its frame times."""
    chroma = np.asarray(chroma_array, dtype=float)
    times = np.asarray(times_array, dtype=float)
    frames = chroma.shape[1]
    if frames == 0:
        return []

    starts, window = _window_starts(frames, times)
    energies = np.stack(
        [chroma[:, start : start + window].sum(axis=1) for start in starts]
    )
    scores = np.stack([_correlations(energy) for energy in energies])
    path = _smooth(scores)
    best = scores[np.arange(len(starts)), path]
    confidence = np.clip(best, 0.0, 1.0)

    frame_keys = np.empty(frames, dtype=int)
    frame_confidence = np.empty(frames, dtype=float)
    for index, start in enumerate(starts):
        stop = starts[index + 1] if index + 1 < len(starts) else frames
        frame_keys[start:stop] = path[index]
        frame_confidence[start:stop] = confidence[index]

    step = float(np.median(np.diff(times))) if frames > 1 else FRAME_DURATION_S
    if not np.isfinite(step) or step <= 0.0:
        step = FRAME_DURATION_S

    boundaries = np.flatnonzero(np.diff(frame_keys) != 0) + 1
    frame_starts = [0, *boundaries.tolist()]
    frame_ends = [*boundaries.tolist(), frames]
    regions: list[KeyRegion] = []
    for first, last in zip(frame_starts, frame_ends):
        regions.append(
            KeyRegion(
                start=float(times[first]),
                end=float(times[last] if last < frames else times[-1] + step),
                key=_KEYS[frame_keys[first]],
                confidence=float(np.mean(frame_confidence[first:last])),
            )
        )

    # Merge sub-threshold runs into the preceding (or, for the first run, the
    # following) region; the surviving region's confidence is duration-weighted.
    while len(regions) > 1:
        short = next(
            (
                index
                for index, region in enumerate(regions)
                if region.end - region.start < config.min_duration_s
            ),
            None,
        )
        if short is None:
            break
        if short == 0:
            left, right = regions[0], regions[1]
            duration_left, duration_right = left.end - left.start, right.end - right.start
            regions[1] = KeyRegion(
                start=left.start,
                end=right.end,
                key=right.key,
                confidence=(
                    left.confidence * duration_left + right.confidence * duration_right
                )
                / (duration_left + duration_right),
            )
            regions.pop(0)
        else:
            left, right = regions[short - 1], regions[short]
            duration_left, duration_right = left.end - left.start, right.end - right.start
            regions[short - 1] = KeyRegion(
                start=left.start,
                end=right.end,
                key=left.key,
                confidence=(
                    left.confidence * duration_left + right.confidence * duration_right
                )
                / (duration_left + duration_right),
            )
            regions.pop(short)
    return regions


def estimate_key_regions(
    features: FeatureSet, config: TuningConfig
) -> list[KeyRegion]:
    """Return successive key regions covering the feature timeline."""
    return estimate_key_regions_from_chroma(features.chroma, features.times, config)
