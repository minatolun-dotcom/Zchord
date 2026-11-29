import subprocess
import sys
from pathlib import Path

from scripts.chordai_baseline import decode_label, frame_accuracy, main, smooth_labels


def test_decode_label_reads_simplified_half():
    assert decode_label(0, ["A9|A7", "Am|Am"]) == "A7"


def test_frame_accuracy_is_time_aligned_not_index_aligned():
    # One prediction at 0.15 s belongs to the G annotation starting at 0.1 s;
    # index-based pairing would wrongly compare it with the C at 0.0 s.
    predicted = [(0.15, "G")]
    truth = [(0.0, "C"), (0.1, "G")]
    raw, simple = frame_accuracy(predicted, truth)
    assert raw == 0.5 and simple == 0.5


def test_frame_accuracy_folds_enharmonics_and_extensions():
    raw, simple = frame_accuracy([(0.0, "Gb")], [(0.0, "F#")])
    assert raw < 1.0 and simple == 1.0


def test_frame_accuracy_respects_segment_end():
    raw, simple = frame_accuracy(
        [(0.2, "G")], [(0.0, 0.1, "C")]
    )
    assert raw == 0.0 and simple == 0.0


def test_smooth_labels_removes_single_step_blip():
    labels = ["C"] * 5 + ["G"] + ["C"] * 5
    assert set(smooth_labels(labels, kernel=3)) == {"C"}


def test_cli_entrypoint_returns_two_on_missing_paths():
    script = Path(__file__).resolve().parents[1] / "scripts" / "chordai_baseline.py"
    result = subprocess.run(
        [sys.executable, str(script), "--chord-model", "missing.tflite"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2


def test_main_rejects_missing_model_paths(tmp_path: Path):
    assert (
        main(
            [
                "--chord-model",
                str(tmp_path / "missing.tflite"),
                "--labels",
                str(tmp_path / "labels.json"),
            ]
        )
        == 2
    )
