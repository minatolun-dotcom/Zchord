"""Convert decoded chord frames into playback segments.

Runs shorter than ``TuningConfig.min_duration_s`` are merged into the
preceding chord. The first run has no predecessor, so it is merged into the
following chord, mirroring the rule used by :mod:`server.key`. Boundaries are
snapped to a beat only when one lies within ``TuningConfig.beat_tolerance_s``;
beat-only snapping is the truthful default because production audio has no
meter ground truth, and ``TuningConfig.meter_beats`` is an explicit assumption
rather than a detected fact. The final end is always kept past the last start.

Segment confidence is the mean of the decoder's bounded frame margins (see
:mod:`server.confidence`). It is a match strength, not a probability.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from statistics import median

from server.confidence import match_strength
from server.decoder import FrameLabel
from server.recognizer import FRAME_DURATION_S
from server.schemas import ChordSegment
from server.tuning import TuningConfig


@dataclass
class _Run:
    """A consecutive stretch of frames sharing one chord symbol."""

    symbol: str
    start: float
    end: float


def _frame_step(labels: list[FrameLabel]) -> float:
    """Infer the frame duration from the labels' timestamps."""
    if len(labels) < 2:
        return FRAME_DURATION_S
    step = float(median(b.time - a.time for a, b in zip(labels, labels[1:])))
    if not math.isfinite(step) or step <= 0.0:
        return FRAME_DURATION_S
    return step


def stabilize_labels(labels: list[FrameLabel]) -> list[FrameLabel]:
    """Drop one-frame symbol blips using a two-of-three majority filter.

    A label survives only if it matches itself on either side; this runs after
    Viterbi decoding and before run grouping so it does not fight the decoder's
    transition prior.
    """
    if len(labels) < 3:
        return list(labels)
    return [
        replace(label, symbol=labels[index - 1].symbol)
        if (
            0 < index < len(labels) - 1
            and labels[index - 1].symbol == labels[index + 1].symbol
            and label.symbol != labels[index - 1].symbol
        )
        else label
        for index, label in enumerate(labels)
    ]


def _beat_period(beats: list[float]) -> float | None:
    """Median positive beat gap, or ``None`` when there is no beat grid."""
    gaps = [later - earlier for earlier, later in zip(beats, beats[1:]) if later > earlier]
    if not gaps:
        return None
    period = float(median(gaps))
    return period if math.isfinite(period) and period > 0.0 else None


def _group_runs(labels: list[FrameLabel], step: float) -> list[_Run]:
    """Group adjacent equal symbols; end each run at the next run's start."""
    starts: list[tuple[str, float]] = []
    for label in labels:
        if not starts or starts[-1][0] != label.symbol:
            starts.append((label.symbol, label.time))
    return [
        _Run(
            symbol=symbol,
            start=start,
            end=starts[index + 1][1] if index + 1 < len(starts) else labels[-1].time + step,
        )
        for index, (symbol, start) in enumerate(starts)
    ]


def _merge_short_runs(runs: list[_Run], min_duration_s: float) -> list[_Run]:
    """Fold sub-threshold runs into the preceding chord, one at a time."""
    merged = list(runs)
    while len(merged) > 1:
        short = next(
            (
                index
                for index, run in enumerate(merged)
                if run.end - run.start < min_duration_s
            ),
            None,
        )
        if short is None:
            break
        if short == 0:
            merged[1] = _Run(merged[1].symbol, merged[0].start, merged[1].end)
            merged.pop(0)
        else:
            merged[short - 1] = _Run(
                merged[short - 1].symbol, merged[short - 1].start, merged[short].end
            )
            merged.pop(short)
    return merged


def _snap(time: float, beats: list[float], tolerance_s: float) -> float:
    """Pull a boundary to the nearest beat only within the tolerance."""
    if not beats:
        return time
    nearest = min(beats, key=lambda beat: (abs(beat - time), beat))
    return nearest if abs(nearest - time) <= tolerance_s else time


def build_segments(
    labels: list[FrameLabel], beats: list[float], config: TuningConfig
) -> list[ChordSegment]:
    """Build chord segments from decoded frames, enforcing the tuning knobs."""
    ordered = stabilize_labels(sorted(labels, key=lambda label: label.time))
    if not ordered:
        return []

    step = _frame_step(ordered)
    period = _beat_period(beats)
    min_duration = (
        max(config.min_duration_s, 0.5 * period) if period is not None else config.min_duration_s
    )
    tolerance = (
        config.beat_snap_fraction * period if period is not None else config.beat_tolerance_s
    )
    runs = _merge_short_runs(_group_runs(ordered, step), min_duration)

    boundaries = [
        _snap(time, beats, tolerance)
        for time in [*(run.start for run in runs), runs[-1].end]
    ]
    # Keep the final end past the last start. A beat may pull an interior
    # boundary backwards, but must not truncate the last analysed frame.
    boundaries[-1] = max(boundaries[-1], ordered[-1].time + step)
    for index in range(1, len(boundaries)):
        if boundaries[index] <= boundaries[index - 1]:
            boundaries[index] = boundaries[index - 1] + step

    provisional = [
        ChordSegment(
            start=boundaries[index],
            end=boundaries[index + 1],
            chord=run.symbol,
            confidence=0.0,
        )
        for index, run in enumerate(runs)
    ]
    strengths = match_strength(ordered, provisional)
    return [
        segment.model_copy(update={"confidence": strength})
        for segment, strength in zip(provisional, strengths)
    ]
