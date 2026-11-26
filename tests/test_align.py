from server.align import BEAT_SNAP_TOLERANCE_S, snap_segments
from server.recognizer import FramePrediction


def test_snap_moves_boundary_to_nearest_beat():
    frames = [FramePrediction(0.0, "C", 0.9), FramePrediction(1.95, "G", 0.8)]
    segments = snap_segments(frames, [0.0, 1.0, 2.0, 3.0])
    assert segments[1].start == 2.0
    assert [s.chord for s in segments] == ["C", "G"]


def test_snap_keeps_boundary_when_no_beat_is_within_tolerance():
    frames = [FramePrediction(0.0, "C", 0.9), FramePrediction(1.55, "G", 0.8)]
    segments = snap_segments(frames, [0.0, 1.0, 2.0, 3.0])
    assert segments[1].start == 1.55
    assert [s.chord for s in segments] == ["C", "G"]


def test_snap_keeps_short_chord_when_boundaries_are_close():
    frames = [FramePrediction(0.0, "C", 0.9), FramePrediction(0.4, "G", 0.8), FramePrediction(0.8, "C", 0.9)]
    assert [s.chord for s in snap_segments(frames, [0.0, 0.25, 0.5, 0.75])] == ["C", "G", "C"]


def test_snap_tolerance_is_120_ms():
    assert BEAT_SNAP_TOLERANCE_S == 0.12


def test_snap_without_beats_keeps_raw_boundaries():
    frames = [FramePrediction(0.0, "C", 0.9), FramePrediction(0.5, "G", 0.8)]
    segments = snap_segments(frames, [])
    assert [s.chord for s in segments] == ["C", "G"]
    assert segments[1].start == 0.5
