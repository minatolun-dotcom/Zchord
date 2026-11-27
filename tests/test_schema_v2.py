"""Stored analyses stay v1-readable while retaining the richer v2 evidence."""

import pytest
from pydantic import ValidationError

import server.config as config
import server.jobs as jobs
from server.key import KeyRegion
from server.schemas import AnalysisResult, ChordSegment, MeterInfo


def test_old_analysis_json_still_validates():
    raw = '{"segments":[],"instrument":"guitar","model":"baseline"}'
    result = AnalysisResult.model_validate_json(raw)
    assert result.bpm is None
    assert result.engine == "legacy"
    assert result.engine_version == "1"
    assert result.key is None
    assert result.key_regions is None
    assert result.match_strength is None
    assert result.meter is None
    assert result.segments == []


def test_v2_fields_round_trip_through_json():
    region = KeyRegion(start=0.0, end=2.0, key="C", confidence=0.4)
    result = AnalysisResult(
        segments=[
            ChordSegment(start=0.0, end=2.0, chord="C7/E", confidence=0.6, bass="E")
        ],
        instrument="guitar",
        model="nnls_v2",
        bpm=100.0,
        engine="nnls_v2",
        engine_version="2",
        key="C",
        key_regions=[region],
        match_strength=[0.6],
        meter=MeterInfo(signature="4/4", confidence=0.8, bar_times=[0.0, 2.0]),
    )
    meter = MeterInfo(signature="4/4", confidence=0.8, bar_times=[0.0, 2.0])

    restored = AnalysisResult.model_validate_json(result.model_dump_json())

    assert restored == result
    assert restored.segments[0].bass == "E"
    assert restored.key_regions == [region]
    assert restored.match_strength == [0.6]
    assert restored.meter == meter


def test_new_fields_still_forbid_unknown_keys():
    with pytest.raises(ValidationError):
        AnalysisResult(
            segments=[], instrument="guitar", model="x", unexpected_v2_field=1
        )
    with pytest.raises(ValidationError):
        ChordSegment(start=0.0, end=1.0, chord="C", confidence=0.5, borrowed=True)


def test_save_correction_preserves_v2_fields(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "songs")
    song_id = "c" * 32
    region = KeyRegion(start=0.0, end=4.0, key="C", confidence=0.4)
    jobs.create_job(song_id, "Song", "upload")
    jobs._write(
        jobs._analysis_path(song_id),
        AnalysisResult(
            segments=[
                ChordSegment(start=0.0, end=4.0, chord="C7", confidence=0.6, bass="E")
            ],
            instrument="guitar",
            model="nnls_v2",
            engine="nnls_v2",
            engine_version="2",
            key="C",
            key_regions=[region],
            match_strength=[0.6],
        ),
    )

    jobs.save_correction(
        song_id,
        [
            ChordSegment(
                start=0.0, end=4.0, chord="Am", confidence=0.7, bass="A"
            )
        ],
    )

    saved = jobs.get_analysis(song_id)
    assert saved.segments[0].chord == "Am"
    assert saved.segments[0].bass == "A"
    assert saved.engine == "nnls_v2"
    assert saved.engine_version == "2"
    assert saved.key == "C"
    assert saved.key_regions == [region]
    assert saved.match_strength == [0.6]
