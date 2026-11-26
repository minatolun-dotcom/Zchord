"""Error buckets: human-readable evidence, never invented ground truth."""

from pathlib import Path

from server.error_analysis import ERROR_BUCKETS, analyse_errors
from server.importer import AnnotationRecord
from server.schemas import ChordSegment


def seg(start: float, end: float, chord: str) -> ChordSegment:
    return ChordSegment(start=start, end=end, chord=chord, confidence=1.0)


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


def test_every_bucket_is_always_present():
    result = analyse_errors([seg(0.0, 1.0, "C")], [rec("A1", [seg(0.0, 1.0, "C")])])
    assert set(result) == set(ERROR_BUCKETS)
    assert all(isinstance(entries, list) for entries in result.values())


def test_wrong_root_bucket_names_both_chords():
    result = analyse_errors([seg(0.0, 1.0, "C")], [rec("A1", [seg(0.0, 1.0, "Am")])])
    assert len(result["wrong_root"]) == 1
    assert "C" in result["wrong_root"][0]
    assert "Am" in result["wrong_root"][0]
    assert result["wrong_quality"] == []


def test_silence_is_a_root_error_not_a_quality_error():
    result = analyse_errors([seg(0.0, 1.0, "N")], [rec("A1", [seg(0.0, 1.0, "Cm")])])
    assert len(result["wrong_root"]) == 1
    assert result["wrong_quality"] == []


def test_wrong_quality_bucket_when_root_agrees():
    result = analyse_errors([seg(0.0, 1.0, "C")], [rec("A1", [seg(0.0, 1.0, "Cm")])])
    assert len(result["wrong_quality"]) == 1
    assert result["wrong_root"] == []
    assert result["false_extension"] == []


def test_false_extension_bucket_is_separate_from_wrong_quality():
    result = analyse_errors([seg(0.0, 1.0, "C7")], [rec("A1", [seg(0.0, 1.0, "C")])])
    assert len(result["false_extension"]) == 1
    assert result["wrong_quality"] == []
    assert result["wrong_root"] == []


def test_inversion_bucket_uses_bass_ground_truth_only():
    annotated = rec("A1", [seg(0.0, 1.0, "C/E")])
    result = analyse_errors([seg(0.0, 1.0, "C")], [annotated])
    assert len(result["inversion"]) == 1

    no_bass = rec("A1", [seg(0.0, 1.0, "C")])
    result = analyse_errors([seg(0.0, 1.0, "C/E")], [no_bass])
    assert result["inversion"] == []  # no bass ground truth: never guessed


def test_missed_and_false_transitions_are_separate_buckets():
    missed = analyse_errors(
        [seg(0.0, 2.0, "C")],
        [rec("A1", [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "G")])],
    )
    assert len(missed["missed_transition"]) == 1
    assert missed["false_transition"] == []

    false = analyse_errors(
        [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "G")],
        [rec("A1", [seg(0.0, 2.0, "C")])],
    )
    assert len(false["false_transition"]) == 1
    assert false["missed_transition"] == []


def test_matched_change_with_large_offset_is_a_timing_error():
    result = analyse_errors(
        [seg(0.0, 1.2, "C"), seg(1.2, 4.0, "G")],
        [rec("A1", [seg(0.0, 1.0, "C"), seg(1.0, 4.0, "G")])],
    )
    assert len(result["timing"]) == 1
    assert "200" in result["timing"][0]
    assert result["missed_transition"] == []
    assert result["false_transition"] == []


def test_key_bucket_needs_both_ground_truth_and_prediction():
    record = rec("A1", [seg(0.0, 1.0, "C")], metadata={"tonic": "C"})
    assert analyse_errors(
        [seg(0.0, 1.0, "C")], [record], predicted_key="D"
    )["key"]
    assert analyse_errors([seg(0.0, 1.0, "C")], [record])["key"] == []
    assert analyse_errors(
        [seg(0.0, 1.0, "C")],
        [rec("A1", [seg(0.0, 1.0, "C")])],
        predicted_key="D",
    )["key"] == []


def test_examples_attribute_annotator_track_and_timeline_link():
    record = rec("A1", [seg(0.0, 1.0, "Am")], track_id="track 1")
    result = analyse_errors([seg(0.0, 1.0, "C")], [record])
    example = result["wrong_root"][0]
    assert "A1" in example
    assert "track%201" in example
    assert "/song/track%201?t=0.00" in example


def test_per_annotator_examples_are_kept_separate():
    records = [
        rec("A1", [seg(0.0, 1.0, "Am")]),
        rec("A2", [seg(0.0, 1.0, "G")]),
    ]
    result = analyse_errors([seg(0.0, 1.0, "C")], records)
    assert len(result["wrong_root"]) == 2
    assert any("A1" in example for example in result["wrong_root"])
    assert any("A2" in example for example in result["wrong_root"])


def test_contiguous_frames_are_reported_as_one_example():
    result = analyse_errors(
        [seg(0.0, 4.0, "C")], [rec("A1", [seg(0.0, 2.0, "G"), seg(2.0, 4.0, "G")])]
    )
    assert len(result["wrong_root"]) == 1
    assert "t=0.00-4.00s" in result["wrong_root"][0]


def test_analysis_is_deterministic():
    predicted = [seg(0.0, 1.0, "C"), seg(1.0, 2.0, "G")]
    records = [rec("A1", [seg(0.0, 2.0, "C")], metadata={"tonic": "C"})]
    first = analyse_errors(predicted, records, predicted_key="D")
    second = analyse_errors(predicted, records, predicted_key="D")
    assert first == second
