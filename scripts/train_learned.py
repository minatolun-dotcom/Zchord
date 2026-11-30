"""Train a compact chord model on real GuitarSet audio (stage 2 research)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from server.importer import import_annotations
from server.learned_model import (
    N_CLASS,
    N_INDEX,
    build_model,
    predict_symbols,
)
from server.simplify import CANONICAL_ROOTS, SIMPLIFIED_QUALITIES, fold_symbol
from server.learned_features import build_features

_QUALITY_INDEX = {quality: index for index, quality in enumerate(SIMPLIFIED_QUALITIES)}


def _step_seconds(args: dict) -> float:
    return (
        int(args.get("group_hop_frame_number", 8))
        * int(args.get("mel_hop_length", 256))
        / int(args.get("resample_freq", 16000))
    )


def load_examples(
    wav_path: Path,
    jams_path: Path,
    args: dict,
    mel_filter: np.ndarray,
    window: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Map 0.128 s feature steps to folded chord class indices."""
    import soundfile as sf

    audio, sample_rate = sf.read(wav_path, dtype="float32", always_2d=True)
    mono = audio.mean(axis=1)
    if sample_rate != int(args.get("resample_freq", 16000)):
        import librosa

        mono = librosa.resample(mono, orig_sr=sample_rate, target_sr=16000)
    features = build_features(mono, args, mel_filter, window)
    records = import_annotations(Path(jams_path))
    segments = [
        (segment.start, segment.end, fold_symbol(segment.chord))
        for record in records[:1]
        for segment in record.segments
    ]
    labels: list[int] = []
    for index in range(len(features)):
        time = index * _step_seconds(args)
        candidates = [item for item in segments if item[0] <= time < item[1]]
        folded = candidates[0][2] if candidates else None
        labels.append(
            folded[0] * len(SIMPLIFIED_QUALITIES) + _QUALITY_INDEX[folded[1]]
            if folded is not None
            else N_INDEX
        )
    return features.astype("float32"), np.asarray(labels, dtype="int64")


def train_epoch(model, features, labels, lr: float = 1e-3, optimizer=None) -> float:
    import torch
    from torch import nn

    if optimizer is None:
        optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    criterion = nn.CrossEntropyLoss()
    model.train()
    total = 0.0
    for start in range(0, len(features), 64):
        batch_x = torch.as_tensor(features[start : start + 64])
        batch_y = torch.as_tensor(labels[start : start + 64])
        optimizer.zero_grad()
        loss = criterion(model(batch_x), batch_y)
        loss.backward()
        optimizer.step()
        total += float(loss.item()) * len(batch_y)
    return total / max(1, len(features))


def _split_tracks(audio_dir: Path) -> tuple[list[Path], list[Path]]:
    """Use the committed split manifests — never reshuffle test tracks."""
    from server.splits import load_splits

    manifest = load_splits()
    train_ids = set(manifest.train)
    test_ids = set(manifest.test)
    train: list[Path] = []
    test: list[Path] = []
    for wav in sorted(audio_dir.rglob("*.wav")):
        track_id = wav.stem.removesuffix("_mic")
        if track_id in train_ids:
            train.append(wav)
        elif track_id in test_ids:
            test.append(wav)
    return train, test


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-dir", required=True)
    parser.add_argument("--annotation-dir", required=True)
    parser.add_argument("--args", required=True)
    parser.add_argument("--mel-filter", required=True)
    parser.add_argument("--window", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--epochs", type=int, default=3)
    values = parser.parse_args(argv)
    args = json.loads(Path(values.args).read_text(encoding="utf-8"))
    mel = np.load(values.mel_filter, allow_pickle=False)
    window = np.load(values.window, allow_pickle=False)
    train, held_out = _split_tracks(Path(values.audio_dir))
    features_list: list[np.ndarray] = []
    labels_list: list[np.ndarray] = []
    for wav in train:
        jams = Path(values.annotation_dir) / (wav.stem.removesuffix("_mic") + ".jams")
        if not jams.exists():
            continue
        features, labels = load_examples(wav, jams, args, mel, window)
        features_list.append(features)
        labels_list.append(labels)
    if not features_list:
        print("no paired training tracks")
        return 2
    features = np.concatenate(features_list)
    labels = np.concatenate(labels_list)
    model = build_model()
    import torch
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    for epoch in range(values.epochs):
        loss = train_epoch(model, features, labels, optimizer=optimizer)
        print(f"epoch {epoch + 1}: loss={loss:.4f}")

    from scripts.chordai_baseline import frame_accuracy

    scores: list[float] = []
    step = _step_seconds(args)
    for wav in held_out:
        jams = Path(values.annotation_dir) / (wav.stem.removesuffix("_mic") + ".jams")
        if not jams.exists():
            continue
        held_features, _ = load_examples(wav, jams, args, mel, window)
        predicted = [
            (index * step, symbol)
            for index, symbol in enumerate(predict_symbols(model, held_features))
        ]
        for record in import_annotations(jams):
            truth = [
                (segment.start, segment.end, segment.chord)
                for segment in record.segments
            ]
            _raw, simple = frame_accuracy(predicted, truth)
            scores.append(simple)
    accuracy = float(np.median(scores)) if scores else 0.0
    print(f"held-out simple9 frame accuracy: {accuracy:.4f} over {len(scores)} annotator streams")
    Path(values.output).parent.mkdir(parents=True, exist_ok=True)
    import torch

    torch.save(model.state_dict(), values.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
