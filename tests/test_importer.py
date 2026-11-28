"""Four-format annotation importer: originals survive additive normalization."""

import json
from pathlib import Path

import pytest

from server.importer import AnnotationRecord, import_annotations, normalize_harte


@pytest.fixture
def jams_path(tmp_path: Path) -> Path:
    """A JAMS file with four expert annotators, as in CASD's JAMS files."""
    data = {
        "file_metadata": {
            "title": "Four annotators",
            "artist": "Test Artist",
            "duration": 8.0,
            "license": "CC BY-NC-SA 4.0",
            "identifiers": {"bbid": "123", "youtube_url": "https://example.invalid/v"},
        },
        "annotations": [
            {
                "annotation_metadata": {
                    "annotator": {"id": f"A{i}", "instrument": "Guitar"},
                    "data_source": "expert human",
                },
                "namespace": "chord_harte",
                "data": [
                    {
                        "time": 0.0,
                        "duration": 2.0,
                        "value": "C:maj",
                        "confidence": 0.75,
                    },
                    {
                        "time": 2.0,
                        "duration": 2.0,
                        "value": f"G:maj/{i}",
                        "confidence": 0.75,
                    },
                ],
                "sandbox": {"reported_difficulty": i},
            }
            for i in range(1, 5)
        ],
    }
    path = tmp_path / "four.jams"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_import_preserves_four_annotators(jams_path):
    records = import_annotations(jams_path)
    assert len({record.annotator_id for record in records}) == 4
    assert all(record.original_label for record in records)


def test_normalize_harte_keeps_note_name_bass():
    assert normalize_harte("C:maj/7") == "C/B"


def test_jams_preserves_originals_metadata_and_confidence(jams_path):
    records = import_annotations(jams_path)
    first = records[0]

    assert isinstance(first, AnnotationRecord)
    assert first.source_path == jams_path
    assert first.source_format == "jams"
    assert first.track_id == "four"
    assert first.annotator_id == "A1"
    assert first.original_label == "C:maj | G:maj/1"
    assert first.normalized == "C | G"
    assert first.license == "CC BY-NC-SA 4.0"
    assert first.metadata["title"] == "Four annotators"
    assert first.metadata["artist"] == "Test Artist"
    assert first.metadata["identifiers.bbid"] == "123"
    assert first.metadata["annotator.instrument"] == "Guitar"
    assert first.metadata["data_source"] == "expert human"
    assert first.metadata["namespace"] == "chord_harte"
    assert first.metadata["sandbox.reported_difficulty"] == "1"
    assert [(s.start, s.end, s.chord, s.confidence) for s in first.segments] == [
        (0.0, 2.0, "C", 0.75),
        (2.0, 4.0, "G", 0.75),
    ]


def test_jams_annotation_level_confidence_reaches_segments(tmp_path):
    path = tmp_path / "confidence.jams"
    path.write_text(
        json.dumps(
            {
                "annotations": [
                    {
                        "annotation_metadata": {
                            "annotator": {"id": "A1"},
                            "confidence": 0.6,
                        },
                        "namespace": "chord_harte",
                        "data": [
                            {"time": 0.0, "duration": 1.0, "value": "C:maj"},
                            {
                                "time": 1.0,
                                "duration": 1.0,
                                "value": "G:maj",
                                "confidence": 0.2,
                            },
                        ],
                    },
                    {
                        "annotation_metadata": {"annotator": {"id": "A2"}},
                        "namespace": "chord_harte",
                        "sandbox": {"confidence": [0.4, 0.5]},
                        "data": [
                            {"time": 0.0, "duration": 1.0, "value": "D:min"},
                            {"time": 1.0, "duration": 1.0, "value": "E:min"},
                        ],
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    records = import_annotations(path)
    assert [r.annotator_id for r in records] == ["A1", "A2"]
    # Annotation-level fallback applies where the event has no confidence;
    # the event's own value still wins.
    assert [s.confidence for s in records[0].segments] == [0.6, 0.2]
    assert [s.confidence for s in records[1].segments] == [0.4, 0.5]


def test_non_chord_jams_annotations_are_skipped(tmp_path):
    path = tmp_path / "mixed.jams"
    path.write_text(
        json.dumps(
            {
                "annotations": [
                    {"namespace": "key_mode", "data": [{"time": 0, "duration": 1, "value": "C"}]},
                    {
                        "namespace": "chord_harte",
                        "annotation_metadata": {"annotator": {"id": "A1"}},
                        "data": [{"time": 0, "duration": 1, "value": "C:maj"}],
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    records = import_annotations(path)
    assert len(records) == 1
    assert records[0].annotator_id == "A1"


def test_lab_reads_whitespace_rows_and_comment_metadata(tmp_path):
    path = tmp_path / "track.lab"
    path.write_text(
        "# annotator: Alice\n0.0 1.5 C:(1,3,5)\n1.5 3.0 G:min\n",
        encoding="utf-8",
    )

    records = import_annotations(path)
    assert len(records) == 1
    record = records[0]
    assert record.source_format == "lab"
    assert record.annotator_id == "Alice"
    assert record.license == "unspecified"
    assert record.original_label == "C:(1,3,5) | G:min"
    assert record.normalized == "C | Gm"
    assert [s.chord for s in record.segments] == ["C", "Gm"]


def test_csv_with_header_groups_annotators(tmp_path):
    path = tmp_path / "track.csv"
    path.write_text(
        "start,end,label,confidence,annotator\n"
        "0.0,1.0,C:maj,0.9,A1\n"
        "1.0,2.0,G:min,0.8,A2\n",
        encoding="utf-8",
    )

    records = import_annotations(path)
    assert [r.annotator_id for r in records] == ["A1", "A2"]
    assert [r.original_label for r in records] == ["C:maj", "G:min"]
    assert [r.segments[0].confidence for r in records] == [0.9, 0.8]
    assert all(r.source_format == "csv" for r in records)


def test_csv_without_header_is_positional(tmp_path):
    path = tmp_path / "track.csv"
    path.write_text("0.0,1.0,C:maj\n1.0,2.0,D:min\n", encoding="utf-8")

    records = import_annotations(path)
    assert len(records) == 1
    record = records[0]
    assert record.annotator_id == "default"
    assert record.original_label == "C:maj | D:min"
    assert record.normalized == "C | Dm"


def test_json_array_is_one_annotation(tmp_path):
    path = tmp_path / "track.json"
    path.write_text(
        json.dumps(
            [
                {"start": 0.0, "end": 1.0, "label": "C:maj"},
                {"start": 1.0, "duration": 1.0, "value": "G:min"},
            ]
        ),
        encoding="utf-8",
    )

    records = import_annotations(path)
    assert len(records) == 1
    assert records[0].source_format == "json"
    assert records[0].original_label == "C:maj | G:min"
    assert records[0].normalized == "C | Gm"
    assert [s.chord for s in records[0].segments] == ["C", "Gm"]


def test_json_object_with_multiple_annotations(tmp_path):
    path = tmp_path / "track.json"
    path.write_text(
        json.dumps(
            {
                "track_id": "json-track",
                "metadata": {"genre": "pop"},
                "annotations": [
                    {
                        "annotator_id": "A1",
                        "data": [{"time": 0, "duration": 1, "value": "C:maj"}],
                    },
                    {
                        "annotator_id": "A2",
                        "data": [{"time": 0, "duration": 1, "value": "D:min"}],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    records = import_annotations(path)
    assert [r.annotator_id for r in records] == ["A1", "A2"]
    assert all(r.track_id == "json-track" for r in records)
    assert records[0].metadata["genre"] == "pop"


def test_original_label_is_kept_verbatim(tmp_path):
    path = tmp_path / "spaced.csv"
    path.write_text('start,end,label\n0.0,1.0,"  C:maj  "\n', encoding="utf-8")

    records = import_annotations(path)
    assert records[0].original_label == "  C:maj  "
    assert records[0].normalized == "C"


def test_json_array_of_annotations_with_level_metadata_stays_multi_record(tmp_path):
    path = tmp_path / "annotations.json"
    path.write_text(
        json.dumps(
            [
                {
                    "annotator_id": "A1",
                    "duration": 10.0,
                    "confidence": 0.9,
                    "data": [{"time": 0.0, "duration": 2.0, "value": "C:maj"}],
                },
                {
                    "annotator_id": "A2",
                    "label": "annotation-level metadata",
                    "data": [{"time": 0.0, "duration": 2.0, "value": "G:min"}],
                },
            ]
        ),
        encoding="utf-8",
    )

    records = import_annotations(path)
    assert [r.annotator_id for r in records] == ["A1", "A2"]
    assert [r.original_label for r in records] == ["C:maj", "G:min"]
    assert records[0].metadata["duration"] == "10.0"
    assert records[0].metadata["confidence"] == "0.9"


def test_unknown_extension_is_rejected(tmp_path):
    path = tmp_path / "track.txt"
    path.write_text("0.0 1.0 C\n", encoding="utf-8")

    with pytest.raises(ValueError, match="unsupported annotation format"):
        import_annotations(path)


def test_malformed_lab_line_is_reported(tmp_path):
    path = tmp_path / "bad.lab"
    path.write_text("0.0 nope C\n", encoding="utf-8")

    with pytest.raises(ValueError, match="bad.lab:1"):
        import_annotations(path)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("C:maj", "C"),
        ("C:min", "Cm"),
        ("C:7", "C7"),
        ("C:(1,b3,5)", "Cm"),
        ("C:(0,4,7,10)", "C7"),
        ("C7(1,3,5)", "C7"),
        ("Db:min7", "C#m7"),
        ("F#:sus4", "F#sus4"),
        ("C:maj/E", "C/E"),
        ("C:min/b3", "Cm/D#"),
        ("C:maj/1", "C"),
        ("C:maj/5", "C/G"),
        ("C:min/b7", "Cm/A#"),
        ("F#:min7/b7", "F#m7/E"),
        ("N", "N"),
        ("NC", "N"),
    ],
)
def test_normalize_harte_canonicalizes_without_losing_bass(raw, expected):
    assert normalize_harte(raw) == expected
