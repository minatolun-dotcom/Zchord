"""Contract tests for v2 frame-to-segment conversion."""

import pytest

from server.decoder import FrameLabel
from server.tuning import TuningConfig

from server.segments import build_segments, stabilize_labels


def test_minimum_duration_merges_short_run():
    labels = [FrameLabel(0, "C", None, .9), FrameLabel(.05, "G", None, .9), FrameLabel(.1, "C", None, .9)]
    segments = build_segments(labels, [], TuningConfig(min_duration_s=0.1))
    assert all(segment.end - segment.start >= 0.1 for segment in segments)


def test_no_labels_produces_no_segments():
    assert build_segments([], [], TuningConfig()) == []


def test_boundaries_snap_only_within_configured_tolerance():
    config = TuningConfig(min_duration_s=0.0, beat_tolerance_s=0.05)
    labels = [FrameLabel(0.48, "C", None, 0.5), FrameLabel(0.98, "G", None, 0.5)]
    segments = build_segments(labels, [0.5], config)
    assert segments[0].start == pytest.approx(0.5)  # 0.02 s from a beat: snap
    assert segments[1].start == pytest.approx(0.98)  # 0.48 s from a beat: keep


def test_final_end_stays_past_last_start_and_boundaries_are_ordered():
    labels = [FrameLabel(0.0, "C", None, 0.5), FrameLabel(0.4, "G", None, 0.5)]
    segments = build_segments(labels, [0.0, 0.4], TuningConfig(min_duration_s=0.0))
    assert [segment.start for segment in segments] == sorted(
        segment.start for segment in segments
    )
    assert segments[-1].end > segments[-1].start


def test_snapped_final_end_does_not_truncate_the_last_frame():
    labels = [FrameLabel(index * 0.1, "C", None, 0.5) for index in range(6)]
    segments = build_segments(
        labels, [0.55], TuningConfig(min_duration_s=0.0, beat_tolerance_s=0.12)
    )
    assert segments[-1].end >= 0.6 - 1e-9  # last frame time + frame step


def test_segment_confidence_averages_frame_margins():
    labels = [FrameLabel(0.0, "C", None, 0.2), FrameLabel(0.1, "C", None, 0.8)]
    segments = build_segments(labels, [], TuningConfig(min_duration_s=0.0))
    assert segments[0].confidence == pytest.approx(0.5)


def test_stabilize_labels_drops_single_frame_blip():
    labels = [FrameLabel(t, s, None, 0.9) for t, s in ((0, "C"), (0.01, "G"), (0.02, "C"))]
    assert [label.symbol for label in stabilize_labels(labels)] == ["C", "C", "C"]


def test_adaptive_min_duration_keeps_one_beat_chord_at_fast_tempo():
    beats = [0.0, 0.3, 0.6, 0.9]
    times = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
    labels = [FrameLabel(t, "C" if t < 0.6 else "G", None, 0.9) for t in times]
    segments = build_segments(labels, beats, TuningConfig())
    assert [segment.chord for segment in segments] == ["C", "G"]


def test_snap_tolerance_is_a_quarter_of_the_beat_period():
    beats = [0.0, 0.5, 1.0, 1.5]
    labels = [FrameLabel(t, "C" if t < 0.61 else "G", None, 0.9) for t in (0.0, 0.3, 0.61, 0.9)]
    segments = build_segments(labels, beats, TuningConfig())
    assert segments[1].start == 0.5
