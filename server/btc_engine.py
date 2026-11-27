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
from server.recognizer import FramePrediction
from server.schemas import AnalysisResult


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


class BTCEngine:
    """Offline BTC-SL chord recognition behind the opt-in engine flag."""

    name = "btc"
    engine_version = "btc-sl-1"

    def analyze(self, wav_path: Path) -> AnalysisResult:
        from server import btc_inference

        model, mean, std = btc_inference.load_btc_model()
        features, frame_duration = btc_inference.compute_btc_features(Path(wav_path))
        predictions = btc_inference.predict_sliding_windows(model, features, mean, std)

        frames: list[FramePrediction] = []
        if predictions is not None and len(predictions) > 0:
            margins = _frame_margins(model, features, mean, std)
            for frame_index, frame_class in enumerate(predictions):
                frames.append(
                    FramePrediction(
                        time=float(frame_index) * float(frame_duration),
                        symbol=btc_inference.idx_to_symbol(int(frame_class)),
                        confidence=float(margins[frame_index]),
                    )
                )

        beats = align.beat_grid(Path(wav_path))
        segments = align.snap_segments(frames, beats)
        return AnalysisResult(
            segments=segments,
            instrument=engine_module.INSTRUMENT,
            model=self.name,
            bpm=engine_module._bpm_from_beats(beats),
            engine=self.name,
            engine_version=self.engine_version,
        )
