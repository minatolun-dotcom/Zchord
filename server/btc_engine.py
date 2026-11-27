"""Opt-in offline BTC (Bi-directional Transformer for Chords) engine.

Wraps the vendored MIT inference helpers from :mod:`server.btc_inference` behind
the :class:`~server.engine.EngineProtocol` seam.  Selected with
``REA_CHORD_ENGINE=btc``; ``legacy`` stays the default until the promotion gate
(Task 5) passes.

The engine never silently falls back to another engine: a missing checkpoint or
a failing audio stage surfaces as an error from :meth:`BTCEngine.analyze`.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch

from server import align
from server import engine as engine_module
from server import features
from server import key
from server import meter as meter_module
from server.recognizer import FramePrediction
from server.schemas import AnalysisResult, ChordSegment
from server.tuning import TuningConfig

# The ChordMini reference inference settings pinned for the BTC engine: 50%
# window overlap with vote accumulation, Gaussian temporal smoothing of logits
# and a 9-frame majority filter over the final per-frame predictions.
BTC_REFERENCE_PREDICTION_OPTIONS: dict[str, bool | float | int] = {
    "use_overlap": True,
    "overlap_ratio": 0.5,
    "smooth_logits": True,
    "use_gaussian": True,
    "smooth_predictions": True,
    "kernel_size": 9,
}


def _frame_margins(model, features, mean, std) -> np.ndarray:
    """Return the per-frame vote margin between the top-1 and top-2 classes.

    The margin is a bounded score in ``[0, 1]`` derived from the softmax
    distribution over the window predictions; it is never reported as a raw
    probability or a percentage.
    """
    feature_tensor = torch.from_numpy(np.asarray(features, dtype=np.float32)).unsqueeze(0)
    mean_tensor = torch.as_tensor(mean, dtype=torch.float32)
    std_tensor = torch.as_tensor(std, dtype=torch.float32)
    with torch.no_grad():
        logits = model((feature_tensor - mean_tensor) / (std_tensor + 1e-8))
        probabilities = torch.softmax(logits, dim=-1)
        top_two = torch.topk(probabilities, 2, dim=-1).values
        margins = top_two[..., 0] - top_two[..., 1]
    return np.clip(margins.detach().cpu().numpy(), 0.0, 1.0).reshape(-1)


def _btc_segments(
    frames: list[FramePrediction],
    beats: list[float],
    frame_duration: float,
) -> list[ChordSegment]:
    """Group BTC frame predictions and snap boundaries with the BTC frame grid.

    Same grouping / beat-snap / min-duration semantics as
    ``server.align.snap_segments``, but every boundary arithmetic uses the
    engine's own frame duration instead of the recognizer's legacy hop-derived
    ``FRAME_DURATION_S`` so BTC segment times stay on the BTC frame grid.
    """
    if not frames:
        return []

    groups: list[list[FramePrediction]] = []
    for frame in frames:
        if groups and groups[-1][0].symbol == frame.symbol:
            groups[-1].append(frame)
        else:
            groups.append([frame])

    boundaries = [group[0].time for group in groups]
    boundaries.append(groups[-1][-1].time + frame_duration)
    snapped = [align._snap_time(time, beats) for time in boundaries]
    # The final boundary must stay past the last chord's snapped start.
    snapped[-1] = max(snapped[-1], snapped[-2] + frame_duration)

    segments: list[ChordSegment] = []
    for index, group in enumerate(groups):
        start, end = snapped[index], snapped[index + 1]
        if end - start < frame_duration - 1e-9:  # epsilon for float round-off
            continue
        if segments:
            start = max(start, segments[-1].end)
            end = max(end, start + frame_duration)
        confidence = sum(frame.confidence for frame in group) / len(group)
        segments.append(
            ChordSegment(
                start=start,
                end=end,
                chord=group[0].symbol,
                confidence=confidence,
            )
        )
    return segments


class BTCEngine:
    """Offline BTC-SL chord recognition behind the opt-in engine flag."""

    name = "btc"
    engine_version = "btc-sl-1"

    def analyze(self, wav_path: Path) -> AnalysisResult:
        from server import btc_inference

        model, mean, std = btc_inference.load_btc_model()
        btc_features, frame_duration = btc_inference.compute_btc_features(Path(wav_path))
        predictions = btc_inference.predict_sliding_windows(
            model, btc_features, mean, std, **BTC_REFERENCE_PREDICTION_OPTIONS
        )

        frames: list[FramePrediction] = []
        if predictions is not None and len(predictions) > 0:
            margins = _frame_margins(model, btc_features, mean, std)
            for frame_index, frame_class in enumerate(predictions):
                frames.append(
                    FramePrediction(
                        time=float(frame_index) * float(frame_duration),
                        symbol=btc_inference.idx_to_symbol(int(frame_class)),
                        confidence=float(margins[frame_index]),
                    )
                )

        beats = align.beat_grid(Path(wav_path))
        segments = _btc_segments(frames, beats, float(frame_duration))
        detected_key: str | None = None
        key_regions = None
        try:
            feature_set = features.compute_features(Path(wav_path), TuningConfig())
            regions = key.estimate_key_regions(feature_set, TuningConfig())
            key_regions = regions or None
            detected_key = (
                max(regions, key=lambda region: region.end - region.start).key
                if regions
                else None
            )
        except Exception:
            # An unreadable feature stage never breaks the BTC analysis.
            detected_key = None
            key_regions = None
        return AnalysisResult(
            segments=segments,
            instrument=engine_module.INSTRUMENT,
            model=self.name,
            bpm=engine_module._bpm_from_beats(beats),
            engine=self.name,
            engine_version=self.engine_version,
            key=detected_key,
            key_regions=key_regions,
            meter=meter_module.estimate_meter(beats, segments),
        )
