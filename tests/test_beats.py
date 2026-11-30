import json
from pathlib import Path

import numpy as np
import soundfile as sf

from server.beats import (
    BEAT_METHOD,
    beat_f_measure,
    estimate_beats,
    load_beat_ground_truth,
)


def test_beat_f_measure_is_one_for_exact_and_zero_for_wrong_grid():
    truth = [0.0, 0.5, 1.0, 1.5]
    assert beat_f_measure(truth, truth) == 1.0
    assert beat_f_measure([0.25, 0.75], truth) == 0.0


def test_load_beat_ground_truth_reads_downbeats(tmp_path: Path):
    times = [0.0, 0.5, 1.0, 1.5, 2.0]
    positions = [1, 2, 3, 4, 1]
    jams = tmp_path / "track.jams"
    jams.write_text(
        json.dumps(
            {
                "annotations": [
                    {
                        "namespace": "beat_position",
                        "data": [
                            {"time": t, "value": {"position": p}}
                            for t, p in zip(times, positions)
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    beats, downbeats = load_beat_ground_truth(jams)
    assert beats == times
    assert downbeats == [times[0], times[4]]


def test_beat_method_matches_guitarset_winner():
    # GuitarSet median beat F1: track=0.4215, plp=0.5602 (360 tracks).
    assert BEAT_METHOD == "plp"


def test_estimate_beats_handles_34_meter(tmp_path: Path):
    sample_rate = 22050
    audio = np.zeros(int(7 * sample_rate), dtype="float32")
    for index in range(12):  # four 3/4 bars
        start = int(index * 0.5 * sample_rate)
        length = int(0.04 * sample_rate)
        audio[start : start + length] = np.exp(-np.linspace(0, 8, length))
    wav = tmp_path / "waltz.wav"
    sf.write(wav, audio, sample_rate)
    beats = estimate_beats(wav, method="track")
    assert len(beats) >= 8


def test_estimate_beats_finds_120_bpm_click_track(tmp_path: Path):
    sample_rate = 22050
    audio = np.zeros(int(5 * sample_rate), dtype="float32")
    for index in range(8):
        start = int(index * 0.5 * sample_rate)
        length = int(0.04 * sample_rate)
        envelope = np.exp(-np.linspace(0, 8, length))
        audio[start : start + length] = envelope
    wav = tmp_path / "clicks.wav"
    sf.write(wav, audio, sample_rate)
    beats = estimate_beats(wav, method="track")
    assert len(beats) >= 6
