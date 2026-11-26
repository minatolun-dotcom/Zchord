"""Beat grid extraction and beat-aligned chord segment construction."""

from collections.abc import Sequence
from pathlib import Path

import librosa

from server.recognizer import (
    FRAME_DURATION_S,
    HOP_LENGTH,
    SAMPLE_RATE,
    FramePrediction,
    load_audio,
)
from server.schemas import ChordSegment

# Chord boundaries may be pulled to a beat by at most this distance backwards;
# forward pulls are bounded by the nearest-beat rule (half a beat interval).
BEAT_SNAP_TOLERANCE_S = 0.12


def beat_grid(wav_path: Path) -> list[float]:
    """Return beat times in seconds detected from the same mono WAV."""
    audio = load_audio(wav_path)
    _, beat_frames = librosa.beat.beat_track(
        y=audio, sr=SAMPLE_RATE, hop_length=HOP_LENGTH
    )
    return [float(time) for time in librosa.frames_to_time(
        beat_frames, sr=SAMPLE_RATE, hop_length=HOP_LENGTH
    )]


def _snap_time(raw: float, beats: Sequence[float]) -> float:
    if not beats:
        return raw
    nearest = min(beats, key=lambda beat: (abs(beat - raw), beat))
    distance = abs(nearest - raw)
    if distance <= BEAT_SNAP_TOLERANCE_S:
        return nearest
    if nearest > raw:
        return nearest
    return raw


def snap_segments(
    frames: Sequence[FramePrediction], beats: Sequence[float]
) -> list[ChordSegment]:
    """Group frames by symbol and snap each boundary to a nearby beat.

    Adjacent different symbols are never merged. A segment whose snapped
    boundaries leave less than one frame of audio is dropped.
    """
    ordered = sorted(frames, key=lambda frame: frame.time)
    if not ordered:
        return []

    groups: list[list[FramePrediction]] = []
    for frame in ordered:
        if groups and groups[-1][0].symbol == frame.symbol:
            groups[-1].append(frame)
        else:
            groups.append([frame])

    raw_boundaries = [group[0].time for group in groups]
    raw_boundaries.append(groups[-1][-1].time + FRAME_DURATION_S)
    boundaries = [_snap_time(time, beats) for time in raw_boundaries]
    # The final boundary must stay past the last chord's snapped start.
    boundaries[-1] = max(boundaries[-1], boundaries[-2] + FRAME_DURATION_S)

    segments: list[ChordSegment] = []
    for index, group in enumerate(groups):
        start, end = boundaries[index], boundaries[index + 1]
        if end - start < FRAME_DURATION_S - 1e-9:  # epsilon for float round-off
            continue
        if segments:
            start = max(start, segments[-1].end)
            end = max(end, start + FRAME_DURATION_S)
        confidence = sum(frame.confidence for frame in group) / len(group)
        segments.append(
            ChordSegment(
                start=start,
                end=end,
                chord=group[0].symbol,
                confidence=confidence,
            )
        )
    return segments
