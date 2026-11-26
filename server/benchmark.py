"""Benchmark loading and accuracy metrics for MIREX-style chord annotations.

Annotations are whitespace-delimited ``start end label`` rows. Labels may use
Harte degree lists (``C:(1,3,5)``) or semitone intervals (``C:(0,4,7)``); both
are folded into the app's v1 chord vocabulary before any comparison.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from pydantic import BaseModel, ConfigDict

from server.config import BENCHMARK_DIR
from server.schemas import ChordSegment
from server.theory import PITCH_NAMES, ROOT_PITCH, SILENCE_LABELS, normalize_symbol

DATASET_NAME = "Isophonics: The Beatles chord annotations"

# A boundary counts only when consecutive predicted chords actually differ.
# An annotated change with no such candidate inside this window is a miss.
BOUNDARY_CAPTURE_WINDOW_S = 0.5
BOUNDARY_MISS_PENALTY_MS = 500.0

_ROOT_RE = re.compile(r"^([A-Ga-g][#b]?)")

# Semitone-interval labels from public MIREX datasets. (0,4,7,2) and
# (0,4,7,14) both denote an added ninth; lookup ignores token order.
_SEMITONE_QUALITY: dict[tuple[int, ...], str] = {
    (0, 4, 7): "",
    (0, 3, 7): "m",
    (0, 4, 7, 10): "7",
    (0, 4, 7, 11): "maj7",
    (0, 3, 7, 10): "m7",
    (0, 2, 7): "sus2",
    (0, 5, 7): "sus4",
    (0, 3, 6): "dim",
    (0, 4, 8): "aug",
    (0, 4, 7, 2): "add9",
    (0, 4, 7, 14): "add9",
}
_SEMITONE_QUALITY_BY_SET = {frozenset(key): value for key, value in _SEMITONE_QUALITY.items()}

# Scale-degree labels as used by Isophonics' Harte-style .lab files.
_DEGREE_QUALITY: dict[frozenset[str], str] = {
    frozenset({"1", "3", "5"}): "",
    frozenset({"1", "b3", "5"}): "m",
    frozenset({"1", "3", "5", "b7"}): "7",
    frozenset({"1", "3", "5", "7"}): "maj7",
    frozenset({"1", "b3", "5", "b7"}): "m7",
    frozenset({"1", "2", "5"}): "sus2",
    frozenset({"1", "4", "5"}): "sus4",
    frozenset({"1", "b3", "b5"}): "dim",
    frozenset({"1", "3", "#5"}): "aug",
    frozenset({"1", "3", "5", "9"}): "add9",
}


class BenchmarkUnavailable(RuntimeError):
    """Raised when the benchmark annotations have not been downloaded."""


class AccuracyMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    duration_weighted_accuracy: float
    median_boundary_error_ms: float
    p90_boundary_error_ms: float
    tracks: int
    dataset: str


def _nearest_semitone_quality(intervals: frozenset[int]) -> str:
    """Fold an unlisted semitone set to the closest supported quality."""
    if 3 in intervals:
        if 6 in intervals:
            return "dim"
        if 8 in intervals:
            return "aug"
        if 10 in intervals:
            return "m7"
        if 11 in intervals:
            return "maj7"
        return "m"
    if 2 in intervals and 4 not in intervals:
        return "sus2"
    if 5 in intervals:
        return "sus4"
    if 6 in intervals:
        return "dim"
    if 8 in intervals:
        return "aug"
    if 10 in intervals:
        return "7"
    if 11 in intervals:
        return "maj7"
    if 14 in intervals or 2 in intervals:
        return "add9"
    return ""


def _nearest_degree_quality(degrees: frozenset[str]) -> str:
    """Fold explicit alterations with no written quality to a v1 quality.

    A degree-list-only label such as ``(1,3,5,b9,#9)`` implies an altered
    dominant chord, so it must not silently become a plain major triad.
    """
    if "b5" in degrees:
        return "dim"
    if "#5" in degrees:
        return "aug"
    if "2" in degrees:
        return "sus2"
    if "4" in degrees:
        return "sus4"
    if {"b9", "#9"} & degrees:
        return "m7" if "b3" in degrees else "7"
    if "b3" in degrees:
        return "m7" if "b7" in degrees else "m"
    if "7" in degrees:
        return "maj7"
    if "b7" in degrees:
        return "7"
    if "9" in degrees:
        return "add9"
    if "6" in degrees:
        return "maj7"
    return ""


def _quality_from_group(group: str) -> str | None:
    tokens = frozenset(
        token.strip().lower().replace("♯", "#").replace("♭", "b")
        for token in group.split(",")
        if token.strip()
    )
    if not tokens:
        return None
    if all(re.fullmatch(r"\d+", token) for token in tokens) and "0" in tokens:
        intervals = frozenset(int(token) for token in tokens)
        return _SEMITONE_QUALITY_BY_SET.get(
            intervals, _nearest_semitone_quality(intervals)
        )
    if "1" not in tokens:
        return None  # alteration-only annotation; keep the written quality
    return _DEGREE_QUALITY.get(tokens, _nearest_degree_quality(tokens))


def _written_quality(text: str) -> str:
    suffix = re.sub(r"\s+", "", text).lstrip(": _")
    if not suffix:
        return ""
    normalized = normalize_symbol("C" + suffix)
    return normalized[1:] if normalized.startswith("C") else ""


def normalize_label(raw: str) -> str:
    """Return a v1 display symbol for a MIREX/Harte dataset label."""
    text = raw.strip().replace("♯", "#").replace("♭", "b")
    if not text or text.upper() in SILENCE_LABELS:
        return "N"

    match = _ROOT_RE.match(text)
    if match is None:
        return "N"
    root_name = match.group(1)
    root_name = root_name[0].upper() + root_name[1:]
    pitch = ROOT_PITCH.get(root_name)
    if pitch is None:
        return "N"
    root = PITCH_NAMES[pitch]

    rest = text[match.end():].split("/", 1)[0]  # slash bass is out of scope in v1
    group = re.search(r"\(([^)]*)\)", rest)
    written = _written_quality(re.sub(r"\([^)]*\)", "", rest))
    if group:
        quality = _quality_from_group(group.group(1))
        if quality is None or not quality:
            quality = written  # a written quality wins over an unrecognized list
    else:
        quality = written
    return root + quality


def ensure_benchmark() -> Path:
    """Return the annotations directory, or raise :class:`BenchmarkUnavailable`."""
    annotations_dir = BENCHMARK_DIR / "annotations"
    if not annotations_dir.is_dir() or not any(annotations_dir.rglob("*.lab")):
        raise BenchmarkUnavailable(
            "benchmark unavailable: run scripts/setup.sh with network access"
        )
    return annotations_dir


def _lab_files(path: Path) -> list[Path]:
    files = (
        sorted(candidate for candidate in path.rglob("*.lab") if candidate.is_file())
        if path.is_dir()
        else ([path] if path.is_file() else [])
    )
    if not files:
        raise BenchmarkUnavailable(f"benchmark unavailable: no .lab files at {path}")
    return files


def _read_lab(path: Path) -> list[ChordSegment]:
    segments: list[ChordSegment] = []
    for number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = line.split()
        if len(fields) < 3:
            raise ValueError(
                f"{path.name}:{number}: expected 'start end label', got {line!r}"
            )
        try:
            start, end = float(fields[0]), float(fields[1])
        except ValueError as exc:
            raise ValueError(
                f"{path.name}:{number}: invalid times in {line!r}"
            ) from exc
        if end < start:
            raise ValueError(f"{path.name}:{number}: end precedes start in {line!r}")
        segments.append(
            ChordSegment(
                start=start,
                end=end,
                chord=normalize_label(" ".join(fields[2:])),
                confidence=1.0,
            )
        )
    return sorted(segments, key=lambda segment: (segment.start, segment.end))


def _positive_segments(
    segments: list[ChordSegment],
) -> list[ChordSegment]:
    return sorted(
        (segment for segment in segments if segment.end > segment.start),
        key=lambda segment: segment.start,
    )


def _duration_accuracy(
    predicted: list[ChordSegment], annotated: list[ChordSegment]
) -> tuple[float, float]:
    """Return (correct seconds, total annotated seconds).

    Every second covered by an annotation is in the denominator, including
    seconds with no prediction. Prediction-only time outside the annotation is
    ignored, so gaps cannot inflate accuracy.
    """
    pred = _positive_segments(predicted)
    ann = _positive_segments(annotated)
    boundaries = sorted({time for segment in pred + ann for time in (segment.start, segment.end)})
    correct = total = 0.0
    pred_index = ann_index = 0
    for start, end in zip(boundaries, boundaries[1:]):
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
            continue  # prediction-only time outside annotations is not scored
        total += end - start  # annotated time with no prediction is incorrect
        if guess is not None and guess.chord == truth.chord:
            correct += end - start
    return correct, total


def _boundary_errors_ms(
    predicted: list[ChordSegment], annotated: list[ChordSegment]
) -> list[float]:
    ordered = _positive_segments(predicted)
    # Repeated starts with an unchanged chord are not detected changes.
    candidates = [
        segment.start
        for previous, segment in zip(ordered, ordered[1:])
        if segment.chord != previous.chord
    ]
    errors: list[float] = []
    previous: str | None = None
    for segment in _positive_segments(annotated):
        if previous is not None and segment.chord != previous:
            error = BOUNDARY_MISS_PENALTY_MS
            if candidates:
                nearest = min(
                    candidates,
                    key=lambda start: (abs(start - segment.start), start),
                )
                difference = abs(nearest - segment.start)
                if difference <= BOUNDARY_CAPTURE_WINDOW_S:
                    error = difference * 1000.0
            errors.append(error)
        previous = segment.chord
    return errors


def evaluate(
    segments: list[ChordSegment], annotations_path: Path
) -> AccuracyMetrics:
    """Score predicted segments against MIREX-style ``.lab`` annotations."""
    files = _lab_files(Path(annotations_path))
    correct = total = 0.0
    errors: list[float] = []
    for path in files:
        annotated = _read_lab(path)
        track_correct, track_total = _duration_accuracy(segments, annotated)
        correct += track_correct
        total += track_total
        errors.extend(_boundary_errors_ms(segments, annotated))

    return AccuracyMetrics(
        duration_weighted_accuracy=correct / total if total > 0 else 0.0,
        median_boundary_error_ms=float(np.median(errors)) if errors else 0.0,
        p90_boundary_error_ms=float(np.percentile(errors, 90)) if errors else 0.0,
        tracks=len(files),
        dataset=DATASET_NAME,
    )
