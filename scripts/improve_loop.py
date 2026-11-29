"""Stage 2 loop: train on real audio, score held-out tracks, log, repeat."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.chordai_baseline import frame_accuracy
from scripts.train_learned import _split_tracks, load_examples, train_epoch
from server.importer import import_annotations
from server.learned_model import build_model, predict_symbols

TARGET_MARGIN = 0.20
LOG_PATH = Path(__file__).resolve().parents[1] / "docs" / "accuracy-iterations.md"


def should_stop(history: list[dict], baseline: dict, patience: int = 2) -> bool:
    """Stop on a decisive win over the baseline or a flat improvement run."""
    if not history:
        return False
    target = float(baseline.get("simple9") or 0.0) + TARGET_MARGIN
    if history[-1]["simple9"] >= target:
        return True
    patience = max(2, patience)
    if len(history) <= patience:
        return False
    recent = history[-patience:]
    gains = [
        later["simple9"] - earlier["simple9"]
        for earlier, later in zip(recent, recent[1:])
    ]
    return all(gain < 0.01 for gain in gains)


def evaluate(model, wavs: list[Path], annotation_dir: Path, args: dict, mel, window, step: float) -> float:
    """Median simple9 accuracy over every annotator on every held-out track."""
    scores: list[float] = []
    for wav in wavs:
        jams = Path(annotation_dir) / (wav.stem.removesuffix("_mic") + ".jams")
        if not jams.exists():
            continue
        features, _ = load_examples(wav, jams, args, mel, window)
        symbols = predict_symbols(model, features)
        predicted = [(index * step, symbol) for index, symbol in enumerate(symbols)]
        for record in import_annotations(jams):
            truth = [
                (segment.start, segment.end, segment.chord)
                for segment in record.segments
            ]
            _raw, simple = frame_accuracy(predicted, truth)
            scores.append(simple)
    return float(np.median(scores)) if scores else 0.0


def log_iteration(row: dict) -> None:
    if not LOG_PATH.exists():
        LOG_PATH.write_text(
            "\n".join(
                [
                    "# Chord accuracy iteration log",
                    "",
                    "> Real GuitarSet audio; held-out tracks never used for training.",
                    "",
                    "| iteration | seed | epochs | lr | simple9 accuracy | baseline |",
                    "|---|---|---|---|---|---|",
                ]
            ),
            encoding="utf-8",
        )
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(
            f"\n| {row['iteration']} | {row['seed']} | {row['epochs']} | "
            f"{row['lr']} | {row['simple9']:.4f} | {row['baseline']:.4f} |"
        )


def run_iteration(config: dict) -> dict:
    import torch

    args = json.loads(Path(config["args"]).read_text(encoding="utf-8"))
    mel = np.load(config["mel"], allow_pickle=False)
    window = np.load(config["window"], allow_pickle=False)
    train, held_out = _split_tracks(Path(config["audio_dir"]))
    features_list, labels_list = [], []
    for wav in train:
        jams = Path(config["annotation_dir"]) / (wav.stem.removesuffix("_mic") + ".jams")
        if not jams.exists():
            continue
        features, labels = load_examples(wav, jams, args, mel, window)
        features_list.append(features)
        labels_list.append(labels)
    if not features_list:
        return {"status": "BLOCKED", "reason": "no paired training tracks"}
    features = np.concatenate(features_list)
    labels = np.concatenate(labels_list)
    model = build_model()
    import torch
    optimizer = torch.optim.Adam(model.parameters(), lr=config["lr"])
    for _ in range(config["epochs"]):
        train_epoch(model, features, labels, lr=config["lr"], optimizer=optimizer)
    step = (
        int(args.get("group_hop_frame_number", 8))
        * int(args.get("mel_hop_length", 256))
        / int(args.get("resample_freq", 16000))
    )
    accuracy = evaluate(
        model, held_out, config["annotation_dir"], args, mel, window, step
    )
    checkpoint = Path(config["output"])
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    if accuracy >= float(config.get("best", 0.0)):
        torch.save(model.state_dict(), checkpoint)
    row = {
        "iteration": config["iteration"],
        "seed": config["seed"],
        "epochs": config["epochs"],
        "lr": config["lr"],
        "simple9": accuracy,
        "baseline": config["baseline"],
        "status": "ok",
    }
    log_iteration(row)
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-dir", required=True)
    parser.add_argument("--annotation-dir", required=True)
    parser.add_argument("--args", required=True)
    parser.add_argument("--mel", required=True)
    parser.add_argument("--window", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--baseline", type=float, default=0.0915)
    parser.add_argument("--iterations", type=int, default=3)
    parser.add_argument("--patience", type=int, default=2)
    values = parser.parse_args(argv)
    history: list[dict] = []
    best = 0.0
    for iteration in range(1, values.iterations + 1):
        config = {
            "best": best,
            "iteration": iteration,
            "audio_dir": values.audio_dir,
            "annotation_dir": values.annotation_dir,
            "args": values.args,
            "mel": values.mel,
            "window": values.window,
            "output": values.output,
            "baseline": values.baseline,
            "seed": iteration - 1,
            "epochs": 2 + iteration,
            "lr": 1e-3 / iteration,
        }
        row = run_iteration(config)
        print(
            f"iteration {iteration}: simple9={row.get('simple9')} "
            f"baseline={values.baseline} status={row['status']}"
        )
        if row["status"] == "BLOCKED":
            break
        history.append(row)
        best = max(best, row["simple9"])
        if should_stop(history, {"simple9": values.baseline}, values.patience):
            print("stopping: target met or improvement plateaued")
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
