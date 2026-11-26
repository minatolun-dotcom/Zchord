"""Contract tests for honest, bounded match strength (never a probability)."""

import pytest

from server.confidence import match_strength
from server.decoder import FrameLabel
from server.schemas import ChordSegment


def test_match_strength_never_exceeds_one():
    labels = [FrameLabel(0, "C", None, .8)]
    assert match_strength(labels, [ChordSegment(start=0, end=1, chord="C", confidence=.8)]) == [pytest.approx(.8)]


def test_match_strength_averages_frames_inside_each_segment():
    labels = [
        FrameLabel(0.0, "C", None, 0.2),
        FrameLabel(0.5, "C", None, 0.8),
        FrameLabel(1.5, "G", None, 0.9),
    ]
    segments = [
        ChordSegment(start=0.0, end=1.0, chord="C", confidence=0.0),
        ChordSegment(start=1.0, end=2.0, chord="G", confidence=0.0),
    ]
    assert match_strength(labels, segments) == [pytest.approx(0.5), pytest.approx(0.9)]


def test_match_strength_clamps_frame_margins_to_unit_interval():
    labels = [FrameLabel(0.0, "C", None, 4.0), FrameLabel(0.5, "C", None, -2.0)]
    segments = [ChordSegment(start=0.0, end=1.0, chord="C", confidence=0.0)]
    assert match_strength(labels, segments) == [pytest.approx(0.5)]


def test_match_strength_is_bounded_when_a_segment_has_no_frames():
    labels = [FrameLabel(0.0, "C", None, 0.9)]
    segments = [
        ChordSegment(start=0.0, end=1.0, chord="C", confidence=0.0),
        ChordSegment(start=1.0, end=2.0, chord="G", confidence=0.0),
    ]
    strengths = match_strength(labels, segments)
    assert len(strengths) == len(segments)
    assert all(0.0 <= value <= 1.0 for value in strengths)
