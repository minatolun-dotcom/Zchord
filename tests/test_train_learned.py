import json
from pathlib import Path

import numpy as np
import soundfile as sf

from scripts.train_learned import build_model, load_examples, train_epoch


def _fixture(tmp_path: Path):
    args = {
        "resample_freq": 16000,
        "mel_n_fft": 2048,
        "mel_hop_length": 256,
        "group_frame_number": 16,
        "group_hop_frame_number": 8,
        "eps": 1.0,
    }
    mel = np.eye(128, 1025, dtype="float32")
    window = np.ones(2048, dtype="float32")
    wav = tmp_path / "tone.wav"
    sr = 16000
    audio = np.zeros(2 * sr, dtype="float32")
    for start in (0, sr):
        audio[start : start + 2048] = np.hanning(2048)
    sf.write(wav, audio, sr)
    jams = tmp_path / "tone.jams"
    jams.write_text(
        json.dumps(
            {
                "annotations": [
                    {
                        "namespace": "chord_harte",
                        "annotation_metadata": {"annotator": {"id": "A1"}},
                        "data": [
                            {"time": 0.0, "duration": 1.0, "value": "C:maj"},
                            {"time": 1.0, "duration": 1.0, "value": "G:maj"},
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    return wav, jams, args, mel, window


def test_load_examples_maps_steps_to_folded_labels(tmp_path):
    wav, jams, args, mel, window = _fixture(tmp_path)
    features, labels = load_examples(wav, jams, args, mel, window)
    assert len(features) == len(labels)
    assert features.shape[1:] == (1, 128, 16)
    assert set(int(label) for label in labels) <= set(range(109))
    assert len(set(int(label) for label in labels)) >= 2


def test_split_tracks_uses_committed_manifests(tmp_path, monkeypatch):
    from server.splits import SplitManifest
    import scripts.train_learned as trainer

    monkeypatch.setattr(
        "server.splits.load_splits",
        lambda: SplitManifest(train=["a"], validation=["b"], test=["c"]),
    )
    audio = tmp_path / "audio"
    audio.mkdir()
    for name in ("a", "b", "c"):
        (audio / f"{name}_mic.wav").write_bytes(b"RIFF")
    train, test = trainer._split_tracks(audio)
    assert [path.stem for path in train] == ["a_mic"]
    assert [path.stem for path in test] == ["c_mic"]


def test_model_forward_and_one_training_epoch(tmp_path):
    import torch

    features, labels = load_examples(*_fixture(tmp_path))
    model = build_model(109)
    out = model(torch.from_numpy(features[:2]))
    assert tuple(out.shape) == (2, 109)
    loss = train_epoch(model, torch.from_numpy(features), torch.from_numpy(labels))
    assert np.isfinite(loss)
