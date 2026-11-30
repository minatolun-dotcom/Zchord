"""V2 metrics: time-aligned, symmetrically folded, per annotator, honestly blocked."""

from pathlib import Path

from server.importer import AnnotationRecord
from server.metrics_v2 import METRIC_NAMES, evaluate_v2, map_chord_for_mode
from server.schemas import ChordSegment


def seg(
    start: float,
    end: float,
    chord: str,
    *,
    bass: str | None = None,
    confidence: float = 1.0,
) -> ChordSegment:
    return ChordSegment(
        start=start, end=end, chord=chord, confidence=confidence, bass=bass
    )


def rec(
    annotator_id: str,
    segments: list[ChordSegment],
    *,
    track_id: str = "song",
    metadata: dict[str, str] | None = None,
) -> AnnotationRecord:
    labels = " | ".join(segment.chord for segment in segments)
    return AnnotationRecord(
        track_id=track_id,
        source_path=Path("/annotations/song.jams"),
        annotator_id=annotator_id,
        source_format="jams",
        original_label=labels,
        normalized=labels,
        segments=segments,
        metadata=metadata or {},
        license="unspecified",
    )


# --- pinned brief tests ----------------------------------------------------


def test_metrics_report_per_annotator_spread():
    predicted = [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "G")]
    record_a1 = rec("A1", [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "G")])
    record_a2 = rec("A2", [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "G")])

    report = evaluate_v2(predicted, [record_a1, record_a2], "intermediate")
    assert len(report.per_annotator) == 2


def test_missing_ground_truth_reports_blocked():
    predicted = [seg(0.0, 1.0, "C")]
    record_without_bass = rec("A1", [seg(0.0, 1.0, "C")])

    report = evaluate_v2(predicted, [record_without_bass], "advanced")
    assert "inversion_accuracy" in report.blocked
    assert report.inversion_accuracy is None


def test_folding_is_symmetric():
    predicted = [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "G")]
    record_with_7th = rec("A1", [seg(0.0, 1.0, "C7"), seg(1.0, 2.0, "G")])

    report = evaluate_v2(predicted, [record_with_7th], "beginner")
    assert report.root_accuracy <= 1.0
    assert report.raw_vocabulary_accuracy is not None
    # Both sides are folded by the same rule: C7 and C agree at display level,
    # while the published raw table still sees the difference.
    assert report.quality_accuracy == 1.0
    assert report.raw_vocabulary_accuracy == 0.5


# --- display-mode mapping mirrors mapChordForMode --------------------------


def test_map_chord_for_mode_mirrors_frontend():
    assert map_chord_for_mode("C7", "beginner") == ("C", True)
    assert map_chord_for_mode("C", "intermediate") == ("C", False)
    assert map_chord_for_mode("Cadd9", "intermediate") == ("C", True)
    assert map_chord_for_mode("C/E", "advanced") == ("C/E", False)
    assert map_chord_for_mode("C/E", "intermediate") == ("C", True)
    assert map_chord_for_mode("Bdim", "beginner") == ("Bm", True)
    assert map_chord_for_mode("Faug", "beginner") == ("F", True)
    assert map_chord_for_mode("N", "advanced") == ("N", False)


def test_symmetric_intermediate_folding_hides_add9_only_in_folded_table():
    report = evaluate_v2(
        [seg(0.0, 1.0, "Cadd9")],
        [rec("A1", [seg(0.0, 1.0, "C")])],
        "intermediate",
    )
    assert report.quality_accuracy == 1.0
    assert report.raw_vocabulary_accuracy == 0.0


def test_beginner_dim_folds_to_minor_on_both_sides():
    report = evaluate_v2(
        [seg(0.0, 1.0, "Bdim")],
        [rec("A1", [seg(0.0, 1.0, "Bm")])],
        "beginner",
    )
    assert report.quality_accuracy == 1.0
    assert report.raw_vocabulary_accuracy == 0.0


def test_advanced_keeps_slash_bass():
    record_with_bass = rec("A1", [seg(0.0, 1.0, "C/E")])
    report = evaluate_v2([seg(0.0, 1.0, "C/E")], [record_with_bass], "advanced")
    assert "inversion_accuracy" not in report.blocked
    assert report.inversion_accuracy == 1.0
    assert report.raw_vocabulary_accuracy == 1.0


def test_bass_mismatch_counts_as_inversion_error():
    record_with_bass = rec("A1", [seg(0.0, 1.0, "C/E")])
    report = evaluate_v2([seg(0.0, 1.0, "C")], [record_with_bass], "advanced")
    assert report.inversion_accuracy == 0.0


# --- duration-weighted core metrics ---------------------------------------


def test_root_quality_and_wcsr_are_duration_weighted():
    predicted = [seg(0.0, 2.0, "C"), seg(2.0, 4.0, "G")]
    annotated = [seg(0.0, 2.0, "C"), seg(2.0, 4.0, "C")]

    report = evaluate_v2(predicted, [rec("A1", annotated)], "intermediate")
    assert report.root_accuracy == 0.5
    assert report.quality_accuracy == 1.0  # both halves are major triads
    assert report.major_minor_accuracy == 1.0
    assert report.wcsr == 0.5
    assert report.raw_vocabulary_accuracy == 0.5


def test_wcsr_weights_extended_chords_more_heavily():
    predicted = [seg(0.0, 1.0, "C"), seg(1.0, 3.0, "G")]
    annotated = [seg(0.0, 1.0, "C"), seg(1.0, 3.0, "C7")]

    report = evaluate_v2(predicted, [rec("A1", annotated)], "intermediate")
    # C: weight 1, correct; C7: weight 1.5, wrong for two seconds.
    assert report.wcsr == 0.25


def test_unmatched_annotated_time_is_incorrect():
    report = evaluate_v2(
        [seg(0.0, 1.0, "C")],
        [rec("A1", [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "C")])],
        "intermediate",
    )
    assert report.root_accuracy == 0.5


# --- transitions, timing and false changes ---------------------------------


def test_transition_precision_recall_false_changes_and_timing():
    predicted = [
        seg(0.0, 1.0, "C"),
        seg(1.0, 1.3, "G"),
        seg(1.3, 4.0, "C"),
    ]
    annotated = [
        seg(0.0, 1.0, "C"),
        seg(1.0, 3.0, "G"),
        seg(3.0, 4.0, "C"),
    ]

    report = evaluate_v2(predicted, [rec("A1", annotated)], "intermediate")
    assert report.transition_precision == 0.5
    assert report.transition_recall == 0.5
    assert report.false_changes_per_minute == 15.0
    assert report.timestamp_median_ms == 250.0
    assert report.timestamp_p90_ms == 450.0


def test_matched_transition_timing_is_measured_in_ms():
    predicted = [seg(0.0, 1.2, "C"), seg(1.2, 4.0, "G")]
    annotated = [seg(0.0, 1.0, "C"), seg(1.0, 4.0, "G")]

    report = evaluate_v2(predicted, [rec("A1", annotated)], "intermediate")
    assert report.transition_precision == 1.0
    assert report.transition_recall == 1.0
    assert report.false_changes_per_minute == 0.0
    assert report.timestamp_median_ms == 200.0
    assert report.timestamp_p90_ms == 200.0


def test_transitions_are_folded_on_both_sides_in_display_tables():
    predicted = [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "C/E")]
    annotated = rec("A1", [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "C/E")])

    beginner = evaluate_v2(predicted, [annotated], "beginner")
    assert "transition_recall" in beginner.blocked  # bass not visible: no changes
    assert beginner.false_changes_per_minute == 0.0

    advanced = evaluate_v2(predicted, [annotated], "advanced")
    assert advanced.transition_recall == 1.0
    assert advanced.transition_precision == 1.0


def test_transition_metrics_blocked_without_annotated_changes():
    report = evaluate_v2(
        [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "G")],
        [rec("A1", [seg(0.0, 2.0, "C")])],
        "intermediate",
    )
    assert "transition_precision" in report.blocked
    assert "transition_recall" in report.blocked
    assert "timestamp_median_ms" in report.blocked
    assert "timestamp_p90_ms" in report.blocked
    # A false-change count is still well defined: every predicted change is false.
    assert report.false_changes_per_minute == 30.0


# --- key ground truth ------------------------------------------------------


def test_key_accuracy_uses_global_key_ground_truth():
    record = rec(
        "A1",
        [seg(0.0, 1.0, "C")],
        metadata={"tonic": "C", "key": "C"},
    )
    assert evaluate_v2(
        [seg(0.0, 1.0, "C")], [record], "intermediate", predicted_key="C"
    ).key_accuracy == 1.0
    assert evaluate_v2(
        [seg(0.0, 1.0, "C")], [record], "intermediate", predicted_key="C#"
    ).key_accuracy == 0.0
    assert evaluate_v2(
        [seg(0.0, 1.0, "C")], [record], "intermediate", predicted_key="c major"
    ).key_accuracy == 1.0


def test_key_accuracy_blocked_without_key_ground_truth_or_prediction():
    no_key = rec("A1", [seg(0.0, 1.0, "C")])
    report = evaluate_v2(
        [seg(0.0, 1.0, "C")], [no_key], "intermediate", predicted_key="C"
    )
    assert "key_accuracy" in report.blocked
    assert report.key_accuracy is None

    has_key = rec("A1", [seg(0.0, 1.0, "C")], metadata={"tonic": "C"})
    report = evaluate_v2([seg(0.0, 1.0, "C")], [has_key], "intermediate")
    assert "key_accuracy" in report.blocked
    assert report.key_accuracy is None


def test_key_change_metadata_is_not_global_key_ground_truth():
    record = rec(
        "A1",
        [seg(0.0, 1.0, "C")],
        metadata={"key_changes": "1.0 C, 2.0 G"},
    )
    report = evaluate_v2(
        [seg(0.0, 1.0, "C")], [record], "advanced", predicted_key="C"
    )
    assert "key_accuracy" in report.blocked


# --- multiple annotators and blocked aggregation ---------------------------


def test_per_annotator_spread_median_and_min():
    predicted = [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "G")]
    records = [
        rec("A1", [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "G")]),
        rec("A2", [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "C")]),
        rec("A3", [seg(0.0, 2.0, "F")]),
    ]

    report = evaluate_v2(predicted, records, "intermediate")
    assert report.annotator_ids == ["A1", "A2", "A3"]
    assert [
        entry["root_accuracy"] for entry in report.per_annotator
    ] == [1.0, 0.5, 0.0]
    assert report.spread["root_accuracy"]["median"] == 0.5
    assert report.spread["root_accuracy"]["min"] == 0.0
    assert report.root_accuracy == 0.5


def test_empty_annotations_block_every_metric():
    report = evaluate_v2([seg(0.0, 1.0, "C")], [], "intermediate")
    assert set(report.blocked) == set(METRIC_NAMES)
    assert all(getattr(report, name) is None for name in METRIC_NAMES)
    assert report.per_annotator == []
    assert report.spread == {}


def test_partial_bass_ground_truth_blocks_global_inversion():
    with_bass = rec("A1", [seg(0.0, 1.0, "C/E")])
    without_bass = rec("A2", [seg(0.0, 1.0, "C")])
    report = evaluate_v2(
        [seg(0.0, 1.0, "C/E")], [with_bass, without_bass], "advanced"
    )
    assert "inversion_accuracy" in report.blocked
    assert report.inversion_accuracy is None
    assert report.per_annotator[0]["inversion_accuracy"] == 1.0
    assert "inversion_accuracy" not in report.per_annotator[1]


def test_intermediate_fold_is_nine_quality_and_pitch_class_based():
    assert map_chord_for_mode("C9", "intermediate") == ("C7", True)
    assert map_chord_for_mode("C", "intermediate") == ("C", False)
    assert map_chord_for_mode("Gb", "intermediate") == map_chord_for_mode("F#", "intermediate")
    assert map_chord_for_mode("Cm7b5", "intermediate") == ("Cdim", True)
    assert map_chord_for_mode("Cadd9", "intermediate") == ("C", True)
    assert map_chord_for_mode("C/E", "intermediate") == ("C", True)
    assert map_chord_for_mode("X", "intermediate") == ("N", False)
