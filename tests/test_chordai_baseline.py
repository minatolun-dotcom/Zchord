from pathlib import Path

from scripts.chordai_baseline import decode_label, main


def test_decode_label_reads_simplified_half():
    assert decode_label(0, ["A9|A7", "Am|Am"]) == "A7"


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
