"""Beat estimation and beat-accuracy helpers.

The production engine still uses :func:`server.align.beat_grid`; this module is
the stage-1 research path that makes beat accuracy measurable on GuitarSet and
lets us choose between librosa's dynamic-programming tracker and PLP.
"""

from __future__ import annotations

import json
from pathlib import Path

import librosa
import numpy as np

from server.recognizer import SAMPLE_RATE, load_audio

# Set from the GuitarSet comparison in docs/accuracy-v2.md; never guessed.
BEAT_METHOD = "plp"
_HOP_LENGTH = 512


def estimate_beats(wav_path: Path, method: str = BEAT_METHOD) -> list[float]:
    """Return detected beat times in seconds for one mono WAV."""
    audio = load_audio(Path(wav_path))
    if method == "track":
        _tempo, frames = librosa.beat.beat_track(
            y=audio, sr=SAMPLE_RATE, hop_length=_HOP_LENGTH
        )
        peaks = np.asarray(frames)
    elif method == "plp":
        pulse = librosa.beat.plp(y=audio, sr=SAMPLE_RATE, hop_length=_HOP_LENGTH)
        peaks = librosa.util.peak_pick(
            pulse,
            pre_max=3,
            post_max=3,
            pre_avg=3,
            post_avg=5,
            delta=0.1,
            wait=5,
        )
    else:
        raise ValueError(f"unknown beat method {method!r}")
    duration = len(audio) / SAMPLE_RATE
    times = [
        float(time)
        for time in librosa.frames_to_time(
            peaks, sr=SAMPLE_RATE, hop_length=_HOP_LENGTH
        )
        if 0.0 <= time <= duration
    ]
    return sorted(times)


def load_beat_ground_truth(jams_path: Path) -> tuple[list[float], list[float]]:
    """Read GuitarSet ``beat_position`` events into (beats, downbeats)."""
    document = json.loads(Path(jams_path).read_text(encoding="utf-8"))
    annotations = document.get("annotations", [])
    for annotation in annotations:
        if annotation.get("namespace") != "beat_position":
            continue
        events = annotation.get("data", [])
        times = [float(event["time"]) for event in events]
        downbeats = [
            float(event["time"])
            for event in events
            if int(event.get("value", {}).get("position", 0)) == 1
        ]
        return times, downbeats
    return [], []


def beat_f_measure(
    predicted: list[float], truth: list[float], tolerance_s: float = 0.07
) -> float:
    """One-to-one nearest-match F1 between two beat grids."""
    if not predicted or not truth:
        return 0.0
    used: set[int] = set()
    matches = 0
    for time in predicted:
        candidates = [
            (abs(time - other), index)
            for index, other in enumerate(truth)
            if index not in used and abs(time - other) <= tolerance_s
        ]
        if candidates:
            matches += 1
            used.add(min(candidates)[1])
    precision = matches / len(predicted)
    recall = matches / len(truth)
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)
