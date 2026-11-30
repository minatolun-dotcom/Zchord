"""Broad, honest chord metrics for the v2 benchmark.

Every displayed metric is computed from elementary intervals formed by the union
of prediction and annotation boundaries.  Prediction-only time is ignored;
annotated time without a prediction counts as incorrect.  Display-mode tables
fold *both* sides with the same rule used by the renderer
(``web/src/components/ModeSwitch.tsx``'s ``mapChordForMode``), and the raw,
rich-vocabulary table is always published alongside them.

A metric whose ground truth is absent is **blocked**: its value is ``None`` and
its name appears in :attr:`MetricsReport.blocked` with a reason in
:attr:`MetricsReport.blocked_reasons`.  No value is guessed and no confidence
is invented.  Annotations are never merged: each one is scored separately in
:attr:`MetricsReport.per_annotator`, and median/min/max spread is published in
:attr:`MetricsReport.spread`.

Only a global key annotation may ground key accuracy; key-change and
borrowed-chord ground truth is not established by the datasets and is never
scored.  Inversion accuracy needs bass/slash annotations.  The Isophonics
benchmark and its constants are consumed, never modified.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict

from server import benchmark
from server.importer import AnnotationRecord
from server.schemas import ChordSegment
from server.simplify import CANONICAL_ROOTS, fold_symbol
from server.theory import INTERVALS, PITCH_NAMES, ROOT_PITCH, SILENCE_LABELS

DisplayMode = Literal["beginner", "intermediate", "advanced"]
DISPLAY_MODES: tuple[str, ...] = ("beginner", "intermediate", "advanced")

METRIC_NAMES: tuple[str, ...] = (
    "root_accuracy",
    "quality_accuracy",
    "major_minor_accuracy",
    "inversion_accuracy",
    "wcsr",
    "transition_precision",
    "transition_recall",
    "false_changes_per_minute",
    "timestamp_median_ms",
    "timestamp_p90_ms",
    "key_accuracy",
    "raw_vocabulary_accuracy",
)

# Shared with the unchanged legacy benchmark so both report the same timing.
BOUNDARY_CAPTURE_WINDOW_S = benchmark.BOUNDARY_CAPTURE_WINDOW_S
BOUNDARY_MISS_PENALTY_MS = benchmark.BOUNDARY_MISS_PENALTY_MS

_CHORD_RE = re.compile(r"^([A-Ga-g][#b]?)(.*)$", re.DOTALL)
_KEY_RE = re.compile(r"^([A-Ga-g][#b]?)")
_INTERMEDIATE = frozenset(
    {"", "m", "7", "maj7", "m7", "sus2", "sus4", "dim", "aug"}
)
_KEY_METADATA_FIELDS = ("tonic", "key", "global_key", "file_metadata.key")


class MetricsReport(BaseModel):
    """All v2 metrics; ``None`` means blocked, never zero-by-default."""

    model_config = ConfigDict(extra="forbid")

    root_accuracy: float | None = None
    quality_accuracy: float | None = None
    major_minor_accuracy: float | None = None
    inversion_accuracy: float | None = None
    wcsr: float | None = None
    transition_precision: float | None = None
    transition_recall: float | None = None
    false_changes_per_minute: float | None = None
    timestamp_median_ms: float | None = None
    timestamp_p90_ms: float | None = None
    key_accuracy: float | None = None
    raw_vocabulary_accuracy: float | None = None
    # One entry per input annotation, in the same order as ``annotator_ids``.
    per_annotator: list[dict[str, float]] = []
    blocked: list[str] = []
    annotator_ids: list[str] = []
    spread: dict[str, dict[str, float]] = {}
    blocked_reasons: dict[str, str] = {}


@dataclass(frozen=True)
class ChordParts:
    root: str
    quality: str
    bass: str | None


def split_chord(symbol: str) -> ChordParts | None:
    """Split a chord symbol into canonical root, written quality and bass."""
    text = (symbol or "").strip().replace("♯", "#").replace("♭", "b")
    if not text:
        return None
    base, separator, bass = text.partition("/")
    match = _CHORD_RE.match(base)
    if match is None:
        return None
    root = match.group(1)[0].upper() + match.group(1)[1:]
    if root not in ROOT_PITCH:
        return None
    return ChordParts(root, match.group(2), bass.strip() or None if separator else None)


def _minor_core(quality: str) -> bool:
    return quality.startswith("m") and not quality.startswith("maj")


def map_chord_for_mode(symbol: str, mode: DisplayMode) -> tuple[str, bool]:
    """Mirror the frontend's ``mapChordForMode``: return (symbol, simplified)."""
    if not symbol or symbol.upper() in SILENCE_LABELS:
        return "N", False
    parts = split_chord(symbol)
    if parts is None:
        return symbol, False

    quality = parts.quality
    visible = quality
    simplified = False
    if mode == "beginner" and quality not in ("", "m"):
        visible = "m" if quality.startswith("dim") or _minor_core(quality) else ""
        simplified = True
    elif mode == "intermediate":
        folded = fold_symbol(symbol)
        if folded is None:
            return "N", False
        pitch_class, quality = folded
        visible = CANONICAL_ROOTS[pitch_class] + quality
        simplified = quality != parts.quality or parts.bass is not None
        return visible, simplified

    chord = parts.root + visible
    if parts.bass is not None:
        if mode == "advanced":
            chord += "/" + parts.bass
        else:
            simplified = True
    return chord, simplified


def raw_symbol(segment: ChordSegment) -> str:
    """Rich stored symbol, including a separate bass field when present."""
    symbol = segment.chord.strip()
    if segment.bass and "/" not in symbol:
        symbol += "/" + segment.bass.strip()
    return symbol


def bass_of(segment: ChordSegment) -> str | None:
    """Bass evidence from the slash symbol or the optional bass field."""
    if segment.bass and segment.bass.strip():
        return segment.bass.strip()
    parts = split_chord(segment.chord)
    return parts.bass if parts else None


def bass_key(text: str | None) -> tuple[str, object]:
    """Canonical comparison key for a bass; unresolved degrees stay verbatim."""
    if not text:
        return ("none", None)
    cleaned = text.strip().replace("♯", "#").replace("♭", "b")
    match = _KEY_RE.match(cleaned)
    if match is not None:
        root = match.group(1)[0].upper() + match.group(1)[1:]
        if root in ROOT_PITCH:
            return ("pitch", ROOT_PITCH[root])
    # A Harte scale-degree bass (e.g. "7") cannot be resolved to a pitch
    # without a key; keep it as text rather than inventing a pitch class.
    return ("text", cleaned.lower())


def root_of(symbol: str) -> str:
    parts = split_chord(symbol)
    return parts.root if parts else "N"


def quality_of(symbol: str) -> str:
    parts = split_chord(symbol)
    return parts.quality if parts else "N"


def major_minor_class(symbol: str) -> str:
    """Classify the third: major, minor, or none (silence/sus/unknown)."""
    parts = split_chord(symbol)
    if parts is None:
        return "none"
    quality = parts.quality
    if quality.startswith("sus"):
        return "none"
    if quality.startswith("dim") or _minor_core(quality):
        return "minor"
    if quality.startswith("aug"):
        return "major"
    if quality in ("", "7", "add9") or quality.startswith("maj"):
        return "major"
    return "none"


def chord_weight(symbol: str) -> float:
    """WCSR weight: triads weigh 1, extended chords gain 0.5 per extra tone."""
    parts = split_chord(symbol)
    if parts is None:
        return 1.0
    tones = len(INTERVALS.get(parts.quality, (0, 4, 7)))
    return 1.0 + 0.5 * max(0, tones - 3)


def canonical_key(text: str | None) -> str | None:
    """Return a canonical 24-key label, or ``None`` when it cannot be read."""
    if not text:
        return None
    cleaned = str(text).strip().replace("♯", "#").replace("♭", "b")
    if cleaned.upper() in SILENCE_LABELS or cleaned.lower() in {
        "unknown",
        "none",
        "n/a",
    }:
        return None
    match = _KEY_RE.match(cleaned)
    if match is None:
        return None
    root = match.group(1)[0].upper() + match.group(1)[1:]
    if root not in ROOT_PITCH:
        return None
    rest = cleaned[match.end() :].strip().lower().lstrip(":_- ")
    minor = (
        (rest.startswith("m") and not rest.startswith("maj"))
        or "minor" in rest
        or rest == "min"
    )
    return PITCH_NAMES[ROOT_PITCH[root]] + ("m" if minor else "")


def annotated_key(record: AnnotationRecord) -> str | None:
    """Read a *global* key from annotation metadata; key changes are ignored."""
    for field in _KEY_METADATA_FIELDS:
        value = record.metadata.get(field)
        key = canonical_key(value)
        if key is not None:
            return key
    return None


@dataclass(frozen=True)
class AlignedFrame:
    """One elementary interval with the segments covering its midpoint."""

    start: float
    end: float
    predicted: ChordSegment | None
    annotated: ChordSegment | None


def aligned_frames(
    predicted: list[ChordSegment], record: AnnotationRecord
) -> list[AlignedFrame]:
    """Align predictions to one annotation without collapsing annotators."""
    pred = sorted(
        (segment for segment in predicted if segment.end > segment.start),
        key=lambda segment: segment.start,
    )
    ann = sorted(
        (segment for segment in record.segments if segment.end > segment.start),
        key=lambda segment: segment.start,
    )
    if not ann:
        return []
    boundaries = sorted(
        {time for s in pred + ann for time in (s.start, s.end)}
    )
    frames: list[AlignedFrame] = []
    pred_index = ann_index = 0
    for start, end in zip(boundaries, boundaries[1:]):
        if end <= start:
            continue
        middle = (start + end) / 2
        while pred_index < len(pred) and pred[pred_index].end <= middle:
            pred_index += 1
        while ann_index < len(ann) and ann[ann_index].end <= middle:
            ann_index += 1
        guess = (
            pred[pred_index]
            if pred_index < len(pred) and pred[pred_index].start <= middle
            else None
        )
        truth = (
            ann[ann_index]
            if ann_index < len(ann) and ann[ann_index].start <= middle
            else None
        )
        if truth is None:
            continue  # prediction-only time is not scored
        frames.append(AlignedFrame(start, end, guess, truth))
    return frames


def chord_changes(
    segments: list[ChordSegment], mode: DisplayMode | None = None
) -> list[tuple[float, str]]:
    """Return (time, symbol) for each real chord change, excluding the start.

    With ``mode``, symbols are folded with the same display rule on both sides;
    without it, the rich stored symbols are used for the raw/error tables.
    """
    ordered = sorted(
        (segment for segment in segments if segment.end > segment.start),
        key=lambda segment: segment.start,
    )
    changes: list[tuple[float, str]] = []
    previous: str | None = None
    for segment in ordered:
        symbol = raw_symbol(segment)
        if mode is not None:
            symbol = map_chord_for_mode(symbol, mode)[0]
        if previous is not None and symbol != previous:
            changes.append((segment.start, symbol))
        previous = symbol
    return changes


def match_changes(
    predicted: list[tuple[float, str]], annotated: list[tuple[float, str]]
) -> tuple[list[tuple[int, int, float]], list[int], list[int]]:
    """Match changes one-to-one within the legacy benchmark's capture window."""
    used: set[int] = set()
    matches: list[tuple[int, int, float]] = []
    missed: list[int] = []
    for ann_index, (ann_time, _) in enumerate(annotated):
        candidates = [
            (abs(pred_time - ann_time), pred_index)
            for pred_index, (pred_time, _) in enumerate(predicted)
            if pred_index not in used
            and abs(pred_time - ann_time) <= BOUNDARY_CAPTURE_WINDOW_S
        ]
        if candidates:
            delta, pred_index = min(candidates)
            used.add(pred_index)
            matches.append((pred_index, ann_index, delta))
        else:
            missed.append(ann_index)
    false = [
        index for index in range(len(predicted)) if index not in used
    ]
    return matches, missed, false


def _evaluate_one(
    predicted: list[ChordSegment],
    record: AnnotationRecord,
    mode: DisplayMode,
    predicted_key: str | None,
) -> tuple[dict[str, float | None], dict[str, str]]:
    """Score one annotator; return metric values and blocking reasons."""
    frames = aligned_frames(predicted, record)
    values: dict[str, float | None] = {}
    reasons: dict[str, str] = {}
    total = sum(frame.end - frame.start for frame in frames)
    if total <= 0:
        return {name: None for name in METRIC_NAMES}, {
            name: "no annotated time span" for name in METRIC_NAMES
        }

    def block(name: str, reason: str) -> None:
        values[name] = None
        reasons[name] = reason

    folded = [
        (
            frame,
            map_chord_for_mode(raw_symbol(frame.predicted), mode)[0]
            if frame.predicted
            else None,
            map_chord_for_mode(raw_symbol(frame.annotated), mode)[0],
        )
        for frame in frames
    ]

    def duration_accuracy(matches: Callable[[str, str], bool]) -> float:
        correct = 0.0
        for frame, guess, truth in folded:
            if guess is not None and matches(guess, truth):
                correct += frame.end - frame.start
        return correct / total

    values["root_accuracy"] = duration_accuracy(
        lambda guess, truth: root_of(guess) == root_of(truth)
    )
    values["quality_accuracy"] = duration_accuracy(
        lambda guess, truth: quality_of(guess) == quality_of(truth)
    )
    values["major_minor_accuracy"] = duration_accuracy(
        lambda guess, truth: major_minor_class(guess) == major_minor_class(truth)
    )
    # The folded symbols are not the raw symbols: compare the stored ones.
    correct_raw = sum(
        frame.end - frame.start
        for frame in frames
        if frame.predicted is not None
        and raw_symbol(frame.predicted) == raw_symbol(frame.annotated)
    )
    values["raw_vocabulary_accuracy"] = correct_raw / total

    weight_total = sum(
        (frame.end - frame.start) * chord_weight(raw_symbol(frame.annotated))
        for frame in frames
    )
    correct_weight = sum(
        (frame.end - frame.start) * chord_weight(raw_symbol(frame.annotated))
        for frame in frames
        if frame.predicted is not None
        and raw_symbol(frame.predicted) == raw_symbol(frame.annotated)
    )
    values["wcsr"] = (
        correct_weight / weight_total if weight_total > 0 else None
    )
    if values["wcsr"] is None:
        block("wcsr", "no weighted annotation")

    if any(bass_of(segment) is not None for segment in record.segments):
        correct_bass = sum(
            frame.end - frame.start
            for frame in frames
            if frame.predicted is not None
            and bass_key(bass_of(frame.predicted)) == bass_key(bass_of(frame.annotated))
        )
        values["inversion_accuracy"] = correct_bass / total
    else:
        block("inversion_accuracy", "no bass or slash annotation")

    predicted_changes = chord_changes(predicted, mode)
    annotated_changes = chord_changes(record.segments, mode)
    matches, missed, false = match_changes(predicted_changes, annotated_changes)
    values["false_changes_per_minute"] = len(false) / (total / 60.0)
    if not annotated_changes:
        for name in (
            "transition_precision",
            "transition_recall",
            "timestamp_median_ms",
            "timestamp_p90_ms",
        ):
            block(name, "no annotated chord changes")
    else:
        if predicted_changes:
            values["transition_precision"] = len(matches) / len(predicted_changes)
        else:
            block("transition_precision", "no predicted chord changes")
        values["transition_recall"] = len(matches) / len(annotated_changes)
        errors = [delta * 1000.0 for _, _, delta in matches]
        errors.extend([BOUNDARY_MISS_PENALTY_MS] * len(missed))
        # Millisecond metrics are rounded to microsecond precision so binary
        # floating-point subtraction does not leak into reported timestamps.
        values["timestamp_median_ms"] = round(float(np.median(errors)), 6)
        values["timestamp_p90_ms"] = round(float(np.percentile(errors, 90)), 6)

    truth_key = annotated_key(record)
    guess_key = canonical_key(predicted_key)
    if truth_key is None:
        block("key_accuracy", "no global key annotation")
    elif guess_key is None:
        block("key_accuracy", "no usable predicted key supplied")
    else:
        values["key_accuracy"] = 1.0 if guess_key == truth_key else 0.0

    return values, reasons


def evaluate_v2(
    predicted: list[ChordSegment],
    annotations: list[AnnotationRecord],
    mode: DisplayMode,
    *,
    predicted_key: str | None = None,
) -> MetricsReport:
    """Score predictions against each human annotation separately.

    ``predicted_key`` is optional; without it (or without global key metadata)
    key accuracy is blocked rather than inferred from chord roots.
    """
    if mode not in DISPLAY_MODES:
        raise ValueError(f"unsupported display mode {mode!r}")

    per_annotator: list[dict[str, float]] = []
    annotator_ids: list[str] = []
    blocked_sets: list[set[str]] = []
    blocked_reasons: dict[str, str] = {}

    for record in annotations:
        values, reasons = _evaluate_one(predicted, record, mode, predicted_key)
        per_annotator.append(
            {name: float(value) for name, value in values.items() if value is not None}
        )
        annotator_ids.append(record.annotator_id)
        blocked_sets.append(set(reasons))
        for name, reason in reasons.items():
            blocked_reasons.setdefault(name, reason)

    if not annotations:
        blocked_reasons = {name: "no annotations" for name in METRIC_NAMES}
        blocked_sets = []

    final: dict[str, float | None] = {}
    spread: dict[str, dict[str, float]] = {}
    blocked: list[str] = []
    for name in METRIC_NAMES:
        values = [entry[name] for entry in per_annotator if name in entry]
        is_blocked = (
            any(name in reasons for reasons in blocked_sets) or not annotations
        )
        if is_blocked:
            blocked.append(name)
        if values:
            array = np.asarray(values, dtype=float)
            # Per-annotator evidence stays visible in the spread even when the
            # headline must be blocked for another annotator's missing truth.
            spread[name] = {
                "median": float(np.median(array)),
                "min": float(array.min()),
                "max": float(array.max()),
            }
        # A blocked metric never gets a single-number headline: that would
        # silently average away the annotators for whom truth is missing.
        final[name] = None if is_blocked else (
            float(np.median(np.asarray(values, dtype=float))) if values else None
        )

    return MetricsReport(
        **final,  # type: ignore[arg-type]
        per_annotator=per_annotator,
        blocked=blocked,
        annotator_ids=annotator_ids,
        spread=spread,
        blocked_reasons=blocked_reasons,
    )
