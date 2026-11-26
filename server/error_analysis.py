"""Human-readable error buckets for v2 benchmark predictions.

Each bucket contains timeline-linked examples attributed to a track and
annotator.  Buckets stay empty when the needed ground truth is absent: a
bass-less annotation cannot produce inversion errors and a missing predicted or
annotated key cannot produce key errors.  Predictions and annotations are never
collapsed into one truth; every annotator contributes its own examples.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from urllib.parse import quote

from server import metrics_v2 as metrics
from server.importer import AnnotationRecord
from server.schemas import ChordSegment
from server.theory import INTERVALS

Bucket = Literal[
    "wrong_root",
    "wrong_quality",
    "false_extension",
    "inversion",
    "missed_transition",
    "false_transition",
    "timing",
    "key",
]

ERROR_BUCKETS: tuple[str, ...] = (
    "wrong_root",
    "wrong_quality",
    "false_extension",
    "inversion",
    "missed_transition",
    "false_transition",
    "timing",
    "key",
)

# A matched change is a timing error only beyond this tolerance; inside the
# benchmark's capture window it is still a correctly detected transition.
TIMING_ERROR_THRESHOLD_MS = 100.0


@dataclass
class _Event:
    start: float
    end: float
    text: str
    track_id: str
    annotator_id: str


def _render(event: _Event) -> str:
    link = f"/song/{quote(event.track_id, safe='')}?t={event.start:.2f}"
    return (
        f"t={event.start:.2f}-{event.end:.2f}s "
        f"[{event.track_id}/{event.annotator_id}] {event.text} "
        f"(timeline: {link})"
    )


def _is_extension(quality: str) -> bool:
    return len(INTERVALS.get(quality, (0, 4, 7))) > 3


def analyse_errors(
    predicted: list[ChordSegment],
    annotations: list[AnnotationRecord],
    *,
    predicted_key: str | None = None,
) -> dict[str, list[str]]:
    """Bucket aligned comparison evidence by error category."""
    events: dict[str, list[_Event]] = {name: [] for name in ERROR_BUCKETS}
    guess_key = metrics.canonical_key(predicted_key)

    def add(
        bucket: str,
        start: float,
        end: float,
        text: str,
        record: AnnotationRecord,
    ) -> None:
        events[bucket].append(
            _Event(start, end, text, record.track_id, record.annotator_id)
        )

    for record in annotations:
        frames = metrics.aligned_frames(predicted, record)
        has_bass_ground_truth = any(
            metrics.bass_of(segment) is not None for segment in record.segments
        )
        for frame in frames:
            if frame.predicted is None or frame.annotated is None:
                continue
            guess = metrics.raw_symbol(frame.predicted)
            truth = metrics.raw_symbol(frame.annotated)
            guess_parts = metrics.split_chord(guess)
            truth_parts = metrics.split_chord(truth)
            guess_root = guess_parts.root if guess_parts else "N"
            truth_root = truth_parts.root if truth_parts else "N"
            guess_quality = guess_parts.quality if guess_parts else "N"
            truth_quality = truth_parts.quality if truth_parts else "N"
            text = f"predicted {guess}, annotated {truth}"

            if guess_root != truth_root:
                add("wrong_root", frame.start, frame.end, text, record)
            elif _is_extension(guess_quality) and not _is_extension(truth_quality):
                add("false_extension", frame.start, frame.end, text, record)
            elif guess_quality != truth_quality:
                add("wrong_quality", frame.start, frame.end, text, record)

            if has_bass_ground_truth and metrics.bass_key(
                metrics.bass_of(frame.predicted)
            ) != metrics.bass_key(metrics.bass_of(frame.annotated)):
                guess_bass = metrics.bass_of(frame.predicted) or "root position"
                truth_bass = metrics.bass_of(frame.annotated) or "root position"
                add(
                    "inversion",
                    frame.start,
                    frame.end,
                    f"predicted bass {guess_bass}, annotated {truth_bass}",
                    record,
                )

        predicted_changes = metrics.chord_changes(predicted)
        annotated_changes = metrics.chord_changes(record.segments)
        matches, missed, false = metrics.match_changes(
            predicted_changes, annotated_changes
        )
        for index in missed:
            time, symbol = annotated_changes[index]
            add(
                "missed_transition",
                time,
                time,
                f"annotated change to {symbol} at t={time:.2f}s not predicted",
                record,
            )
        for index in false:
            time, symbol = predicted_changes[index]
            add(
                "false_transition",
                time,
                time,
                f"predicted change to {symbol} at t={time:.2f}s not annotated",
                record,
            )
        for pred_index, ann_index, delta in matches:
            milliseconds = delta * 1000.0
            if milliseconds > TIMING_ERROR_THRESHOLD_MS:
                time = annotated_changes[ann_index][0]
                add(
                    "timing",
                    time,
                    time,
                    f"change at t={time:.2f}s offset {milliseconds:.0f} ms "
                    f"(predicted t={predicted_changes[pred_index][0]:.2f}s)",
                    record,
                )

        truth_key = metrics.annotated_key(record)
        if guess_key is not None and truth_key is not None and guess_key != truth_key:
            start = min(segment.start for segment in record.segments)
            end = max(segment.end for segment in record.segments)
            add(
                "key",
                start,
                end,
                f"global key predicted {guess_key}, annotated {truth_key}",
                record,
            )

    result: dict[str, list[str]] = {}
    for name in ERROR_BUCKETS:
        ordered = sorted(
            events[name],
            key=lambda event: (
                event.track_id,
                event.annotator_id,
                event.start,
                event.end,
                event.text,
            ),
        )
        merged: list[_Event] = []
        for event in ordered:
            if merged:
                previous = merged[-1]
                if (
                    previous.end == event.start
                    and previous.text == event.text
                    and previous.track_id == event.track_id
                    and previous.annotator_id == event.annotator_id
                ):
                    previous.end = event.end
                    continue
            merged.append(event)
        result[name] = [_render(event) for event in merged]
    return result
