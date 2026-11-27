"""Meter (time signature) inference from the beat grid and chord changes."""

import pytest

from server.meter import estimate_meter
from server.schemas import ChordSegment, MeterInfo


def _beats(count: int) -> list[float]:
    """120 BPM: one beat every 0.5 s."""
    return [index * 0.5 for index in range(count)]


def test_estimate_meter_reads_4_4_at_120_bpm():
    # Beats at 0, 0.5, 1.0, ...; chord changes at beats 0 and 4 (times 0.0 and 2.0).
    beats = _beats(9)  # 0.0 .. 4.0
    segments = [
        ChordSegment(start=0.0, end=2.0, chord="C", confidence=0.9),
        ChordSegment(start=2.0, end=4.0, chord="G", confidence=0.8),
    ]

    meter = estimate_meter(beats, segments)

    assert meter is not None
    assert meter.signature == "4/4"
    # A 4/4 bar at 120 BPM lasts 4 beats = 2.0 s; bar starts are 0, 2 and 4.
    assert meter.bar_times == [0.0, 2.0, 4.0]


def test_estimate_meter_reads_3_4_for_triplet_changes():
    beats = _beats(10)  # 0.0 .. 4.5
    segments = [
        ChordSegment(start=0.0, end=1.5, chord="C", confidence=0.9),
        ChordSegment(start=1.5, end=3.0, chord="G", confidence=0.8),
        ChordSegment(start=3.0, end=4.5, chord="Am", confidence=0.7),
    ]

    meter = estimate_meter(beats, segments)

    assert meter is not None
    assert meter.signature == "3/4"


def test_estimate_meter_returns_none_without_change_evidence():
    beats = _beats(9)
    segments = [ChordSegment(start=0.0, end=4.0, chord="C", confidence=0.9)]

    assert estimate_meter(beats, segments) is None


def test_meter_info_round_trips_through_json():
    meter = MeterInfo(signature="4/4", confidence=0.8, bar_times=[0.0, 2.0])

    restored = MeterInfo.model_validate_json(meter.model_dump_json())

    assert restored == meter
