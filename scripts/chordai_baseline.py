"""Research-only Chord.ai TFLite baseline — never part of the product.

This script accepts externally supplied TFLite models and metadata paths. It
does not ship, copy, download or write any proprietary model file. Its numbers
are APPROXIMATE: the app's postprocessing lives in a native library whose
thresholds were not recovered, so window stitching and smoothing here are our
own. Use it to set a target for a locally trained model, never as a product
feature or an accuracy claim about Zchord.
"""

from __future__ import annotations

import argparse
import bisect
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from server.simplify import fold_symbol


def decode_label(index: int, labels: list[str]) -> str:
    """Return the simplified half of a ``fine|simple`` label entry."""
    if index < 0 or index >= len(labels):
        return "N"
    return labels[index].split("|")[-1]


def build_features(
    audio: np.ndarray,
    args: dict,
    mel_filter_bank: np.ndarray,
    window: np.ndarray,
) -> np.ndarray:
    """Compute grouped log-mel features: (steps, 1, 128, 16) at 0.128 s/step."""
    import librosa

    sample_rate = int(args.get("resample_freq", 16000))
    n_fft = int(args.get("mel_n_fft", 2048))
    hop = int(args.get("mel_hop_length", 256))
    stft = librosa.stft(audio, n_fft=n_fft, hop_length=hop, window=window)
    mel = np.asarray(mel_filter_bank, dtype=float) @ (np.abs(stft) ** 2)
    log_mel = np.log1p(mel / float(args.get("eps", 1.0)))
    # Local normalization: a moving mean over ~1 s, as a stand-in for the
    # app's native local-norm stage (exact parameters unavailable).
    radius = max(1, int(round(sample_rate / hop)))
    kernel = np.ones(2 * radius + 1) / (2 * radius + 1)
    padded = np.pad(log_mel, ((0, 0), (radius, radius)), mode="edge")
    local_mean = np.stack(
        [np.convolve(padded[band], kernel, mode="valid") for band in range(padded.shape[0])]
    )
    normalized = log_mel - local_mean[:, : log_mel.shape[1]]
    group = int(args.get("group_frame_number", 16))
    frame_step = int(args.get("group_hop_frame_number", 8))
    if normalized.shape[1] < group:
        normalized = np.pad(normalized, ((0, 0), (0, group - normalized.shape[1])))
    steps = 1 + (normalized.shape[1] - group) // frame_step
    groups = np.stack(
        [
            normalized[:, index * frame_step : index * frame_step + group]
            for index in range(steps)
        ]
    )
    return groups[:, None, :, :].astype("float32")


def smooth_labels(labels: list[str], kernel: int = 9) -> list[str]:
    """Majority-filter a label timeline with edge-padded windows."""
    if not labels or kernel < 1:
        return list(labels)
    half = kernel // 2
    padded = [labels[0]] * half + labels + [labels[-1]] * half
    return [
        max(window, key=window.count)
        for window in (padded[index : index + kernel] for index in range(len(labels)))
    ]


def frame_accuracy(
    predicted: list[tuple[float, str]], truth: list[tuple[float, str]]
) -> tuple[float, float]:
    """Return (raw, simple9) accuracy with time-based segment matching."""
    if not predicted or not truth:
        return 0.0, 0.0
    ordered = sorted(truth, key=lambda item: item[0])
    starts = [item[0] for item in ordered]
    used: set[int] = set()
    raw_hits = 0
    simple_hits = 0
    for time, symbol in predicted:
        index = bisect.bisect_right(starts, time) - 1
        if index < 0:
            continue
        annotated = ordered[index][1]
        used.add(index)
        if symbol == annotated:
            raw_hits += 1
        if fold_symbol(symbol) == fold_symbol(annotated):
            simple_hits += 1
    total = len(predicted) + max(0, len(truth) - len(used))
    if total == 0:
        return 0.0, 0.0
    return raw_hits / total, simple_hits / total


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chord-model")
    parser.add_argument("--seq-model")
    parser.add_argument("--beats-model")
    parser.add_argument("--labels")
    parser.add_argument("--args")
    parser.add_argument("--mel-filter")
    parser.add_argument("--window")
    parser.add_argument("--audio-dir")
    parser.add_argument("--annotation-dir")
    parser.add_argument("--output")
    return parser


def main(argv: list[str] | None = None) -> int:
    values = _parser().parse_args(argv)
    required = (
        values.chord_model,
        values.seq_model,
        values.beats_model,
        values.labels,
        values.args,
        values.mel_filter,
        values.window,
        values.audio_dir,
        values.annotation_dir,
        values.output,
    )
    if any(not value for value in required):
        print("all model, metadata, audio and output paths are required")
        return 2
    paths = [Path(str(value)) for value in required[:-1]]
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        print("missing required paths: " + ", ".join(missing))
        return 2
    try:
        from ai_edge_litert.interpreter import Interpreter
    except ImportError:
        print("ai-edge-litert is required for this research script")
        return 2

    args = json.loads(paths[4].read_text(encoding="utf-8"))
    labels = json.loads(paths[3].read_text(encoding="utf-8"))[0]["labels"]
    mel_filter = np.load(paths[5], allow_pickle=False)
    window = np.load(paths[6], allow_pickle=False)
    interpreter = Interpreter(str(paths[1]))
    interpreter.allocate_tensors()
    input_details = interpreter.get_input_details()[0]
    output_details = interpreter.get_output_details()[0]

    from server.importer import import_annotations

    step_seconds = (
        int(args.get("group_hop_frame_number", 8))
        * int(args.get("mel_hop_length", 256))
        / int(args.get("resample_freq", 16000))
    )
    scores: list[tuple[float, float]] = []
    for wav in sorted(Path(paths[7]).rglob("*.wav")):
        audio, sample_rate = __import__("soundfile").read(wav, dtype="float32", always_2d=True)
        mono = audio.mean(axis=1)
        if sample_rate != 16000:
            import librosa

            mono = librosa.resample(mono, orig_sr=sample_rate, target_sr=16000)
        features = build_features(mono, args, mel_filter, window)
        accumulated = np.zeros((len(features), 744), dtype="float32")
        counts = np.zeros(len(features), dtype="float32")
        for start in range(0, len(features), 200):  # 50 % overlap voting
            block = features[start : start + 400]
            if len(block) < 400:
                block = np.pad(block, ((0, 400 - len(block)), (0, 0), (0, 0), (0, 0)))
            interpreter.set_tensor(input_details["index"], block[None])
            interpreter.invoke()
            logits = interpreter.get_tensor(output_details["index"])[0]
            length = min(400, len(features) - start)
            accumulated[start : start + length] += logits[:length]
            counts[start : start + length] += 1
        counts[counts == 0] = 1
        voted = (accumulated / counts[:, None]).argmax(axis=-1)
        smooth = smooth_labels([decode_label(int(index), labels) for index in voted])
        predictions = [(index * step_seconds, symbol) for index, symbol in enumerate(smooth)]
        for jams in sorted(Path(paths[8]).rglob("*.jams")):
            if jams.stem not in wav.stem and wav.stem.removesuffix("_mic") != jams.stem:
                continue
            for record in import_annotations(jams):
                truth = [(segment.start, segment.chord) for segment in record.segments]
                scores.append(frame_accuracy(predictions, truth))
                break
            break

    report = [
        "# APPROXIMATE BASELINE — Chord.ai TFLite (research only)",
        "",
        "> Not a Zchord accuracy claim. The app's native postprocessing thresholds",
        "> were not recovered; window stitching and smoothing here are our own.",
        "> Predictions are matched to annotations by time, but each 0.128 s step",
        "> is scored once; this is still an approximate baseline.",
        "> Model files are external and are never committed or shipped.",
        "",
        f"Tracks scored: {len(scores)}",
        "",
        "| fold | mean accuracy | median accuracy |",
        "|---|---|---|",
    ]
    for index, name in enumerate(("raw", "simple9")):
        fold_scores = [entry[index] for entry in scores]
        report.append(
            f"| {name} | {float(np.mean(fold_scores)) if fold_scores else 'BLOCKED'} | "
            f"{float(np.median(fold_scores)) if fold_scores else 'BLOCKED'} |"
        )
    report.append("")
    Path(values.output).write_text("\n".join(report), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
