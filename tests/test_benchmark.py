from pathlib import Path

import pytest

import server.benchmark as benchmark
from server.schemas import ChordSegment


def _segment(start: float, end: float, chord: str) -> ChordSegment:
    return ChordSegment(start=start, end=end, chord=chord, confidence=1.0)


def ann_path_with(
    segments: list[ChordSegment], root: Path, name: str = "track.lab"
) -> Path:
    """Write a small synthetic MIREX-style .lab annotation file."""
    path = root / name
    path.write_text(
        "".join(
            f"{segment.start:.6f} {segment.end:.6f} {segment.chord}\n"
            for segment in segments
        ),
        encoding="utf-8",
    )
    return path


def test_missing_benchmark_reports_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr(benchmark, "BENCHMARK_DIR", tmp_path / "absent")
    with pytest.raises(benchmark.BenchmarkUnavailable, match="benchmark unavailable"):
        benchmark.ensure_benchmark()


def test_present_benchmark_returns_annotations_dir(tmp_path, monkeypatch):
    annotations = tmp_path / "annotations"
    annotations.mkdir()
    ann_path_with([_segment(0.0, 1.0, "C")], annotations)
    monkeypatch.setattr(benchmark, "BENCHMARK_DIR", tmp_path)

    assert benchmark.ensure_benchmark() == annotations


def test_empty_annotations_dir_is_still_unavailable(tmp_path, monkeypatch):
    annotations = tmp_path / "annotations"
    annotations.mkdir()
    monkeypatch.setattr(benchmark, "BENCHMARK_DIR", tmp_path)

    with pytest.raises(benchmark.BenchmarkUnavailable, match="benchmark unavailable"):
        benchmark.ensure_benchmark()


def test_evaluate_computes_duration_weighted_accuracy(tmp_path):
    pred = [_segment(0.0, 2.0, "C"), _segment(2.0, 4.0, "G")]
    ann = [_segment(0.0, 2.0, "C"), _segment(2.0, 4.0, "C")]
    metrics = benchmark.evaluate(pred, ann_path_with(ann, tmp_path))

    assert metrics.duration_weighted_accuracy == pytest.approx(0.5)
    assert metrics.tracks == 1
    assert metrics.dataset == benchmark.DATASET_NAME


def test_evaluate_ignores_time_outside_annotation(tmp_path):
    pred = [_segment(0.0, 4.0, "C")]
    ann = [_segment(0.0, 1.0, "C")]
    metrics = benchmark.evaluate(pred, ann_path_with(ann, tmp_path))

    assert metrics.duration_weighted_accuracy == pytest.approx(1.0)


def test_unmatched_annotation_time_counts_as_incorrect(tmp_path):
    pred = [_segment(0.0, 1.0, "C")]
    ann = [_segment(0.0, 1.0, "C"), _segment(1.0, 2.0, "C")]
    metrics = benchmark.evaluate(pred, ann_path_with(ann, tmp_path))

    assert metrics.duration_weighted_accuracy == pytest.approx(0.5)


def test_boundary_constants_are_pinned():
    assert benchmark.BOUNDARY_CAPTURE_WINDOW_S == 0.5
    assert benchmark.BOUNDARY_MISS_PENALTY_MS == 500.0


def test_repeated_predicted_starts_are_not_boundary_candidates(tmp_path):
    pred = [
        _segment(0.0, 1.0, "C"),
        _segment(1.0, 1.05, "C"),
        _segment(1.05, 2.0, "C"),
    ]
    ann = [_segment(0.0, 1.02, "C"), _segment(1.02, 2.0, "G")]
    metrics = benchmark.evaluate(pred, ann_path_with(ann, tmp_path))

    assert metrics.median_boundary_error_ms == pytest.approx(500.0)
    assert metrics.p90_boundary_error_ms == pytest.approx(500.0)


def test_missed_annotated_change_penalized_500_ms(tmp_path):
    pred = [_segment(0.0, 4.0, "C")]
    ann = [_segment(0.0, 2.0, "C"), _segment(2.0, 4.0, "G")]
    metrics = benchmark.evaluate(pred, ann_path_with(ann, tmp_path))

    assert metrics.duration_weighted_accuracy == pytest.approx(0.5)
    assert metrics.median_boundary_error_ms == pytest.approx(500.0)
    assert metrics.p90_boundary_error_ms == pytest.approx(500.0)


def test_boundary_errors_stay_in_milliseconds_within_capture_window(tmp_path):
    pred = [
        _segment(0.0, 1.2, "C"),
        _segment(1.2, 2.4, "G"),
        _segment(2.4, 4.0, "C"),
    ]
    ann = [
        _segment(0.0, 1.0, "C"),
        _segment(1.0, 2.0, "G"),
        _segment(2.0, 4.0, "C"),
    ]
    metrics = benchmark.evaluate(pred, ann_path_with(ann, tmp_path))

    assert metrics.median_boundary_error_ms == pytest.approx(300.0)
    assert metrics.p90_boundary_error_ms == pytest.approx(380.0)


def test_evaluate_collects_boundary_error_percentiles(tmp_path):
    pred = [
        _segment(0.0, 1.0, "C"),
        _segment(1.0, 2.0, "G"),
        _segment(2.0, 4.0, "C"),
    ]
    ann = [
        _segment(0.0, 1.05, "C"),
        _segment(1.05, 3.0, "G"),
        _segment(3.0, 4.0, "C"),
    ]
    metrics = benchmark.evaluate(pred, ann_path_with(ann, tmp_path))

    # The change at 3.0 s is 1000 ms from the nearest true predicted change,
    # outside the 500 ms capture window, so it is scored as a 500 ms miss.
    assert metrics.median_boundary_error_ms == pytest.approx(275.0)
    assert metrics.p90_boundary_error_ms == pytest.approx(455.0)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("C:(0,4,7)", "C"),
        ("C:(0,3,7)", "Cm"),
        ("C:(0,4,7,10)", "C7"),
        ("C:(0,4,7,11)", "Cmaj7"),
        ("C:(0,3,7,10)", "Cm7"),
        ("C:(0,2,7)", "Csus2"),
        ("C:(0,5,7)", "Csus4"),
        ("C:(0,3,6)", "Cdim"),
        ("C:(0,4,8)", "Caug"),
        ("C:(0,4,7,2)", "Cadd9"),
        ("C:(0,4,7,14)", "Cadd9"),
        ("C:(1,3,5)", "C"),
        ("C:(1,b3,5)", "Cm"),
        ("C:(1,3,5,b7)", "C7"),
        ("C:(1,3,5,7)", "Cmaj7"),
        ("C:(1,b3,5,b7)", "Cm7"),
        ("C:(1,2,5)", "Csus2"),
        ("C:(1,4,5)", "Csus4"),
        ("C:(1,b3,b5)", "Cdim"),
        ("C:(1,3,#5)", "Caug"),
        ("C:(1,3,5,9)", "Cadd9"),
    ],
)
def test_explicit_mirex_label_mappings(raw, expected):
    assert benchmark.normalize_label(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("C:(1,3,5,b9,#9)", "C7"),
        ("C:(1,b3,5,b9)", "Cm7"),
        ("C:(1,b3,5,b5)", "Cdim"),
        ("C:(1,3,5,#5)", "Caug"),
    ],
)
def test_altered_degree_lists_fold_to_nearest_quality(raw, expected):
    assert benchmark.normalize_label(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("N", "N"),
        ("NC", "N"),
        ("X", "N"),
        ("Db:(1,b3,5)", "C#m"),
        ("C7(1,3,5)", "C7"),
        ("E:(1,b7)/b7", "E7"),
        ("E:9", "E7"),
    ],
)
def test_dataset_label_edge_cases(raw, expected):
    assert benchmark.normalize_label(raw) == expected


def test_evaluate_normalizes_semitone_annotations(tmp_path):
    ann = tmp_path / "track.lab"
    ann.write_text("0.000000 2.000000 C:(0,3,7)\n", encoding="utf-8")
    metrics = benchmark.evaluate([_segment(0.0, 2.0, "Cm")], ann)

    assert metrics.duration_weighted_accuracy == pytest.approx(1.0)


def test_evaluate_counts_tracks_from_annotation_directory(tmp_path):
    annotations = tmp_path / "annotations"
    annotations.mkdir()
    ann_path_with([_segment(0.0, 1.0, "C")], annotations, "a.lab")
    ann_path_with([_segment(0.0, 1.0, "C")], annotations, "b.lab")

    metrics = benchmark.evaluate([_segment(0.0, 1.0, "C")], annotations)

    assert metrics.tracks == 2
    assert metrics.duration_weighted_accuracy == pytest.approx(1.0)


def test_malformed_annotation_line_is_reported(tmp_path):
    ann = tmp_path / "track.lab"
    ann.write_text("0.000000 not-a-time C\n", encoding="utf-8")

    with pytest.raises(ValueError, match="track.lab:1"):
        benchmark.evaluate([_segment(0.0, 1.0, "C")], ann)
