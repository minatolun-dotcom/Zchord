"""Compact chord model definition and decoding for the opt-in learned engine."""

from __future__ import annotations

import numpy as np

from server.simplify import CANONICAL_ROOTS, SIMPLIFIED_QUALITIES

N_CLASS = len(CANONICAL_ROOTS) * len(SIMPLIFIED_QUALITIES)
N_INDEX = N_CLASS
_QUALITY_INDEX = {quality: index for index, quality in enumerate(SIMPLIFIED_QUALITIES)}


def class_index(symbol: str) -> int:
    """Map a written symbol to a model class, or N for silence/unknown."""
    from server.simplify import fold_symbol

    folded = fold_symbol(symbol)
    if folded is None:
        return N_INDEX
    pitch_class, quality = folded
    return pitch_class * len(SIMPLIFIED_QUALITIES) + _QUALITY_INDEX[quality]


def build_model(n_classes: int = N_CLASS + 1):
    import torch
    from torch import nn

    return nn.Sequential(
        nn.Conv2d(1, 16, 3, padding=1),
        nn.ReLU(),
        nn.Conv2d(16, 32, 3, padding=1),
        nn.ReLU(),
        nn.MaxPool2d(2),
        nn.Flatten(),
        nn.Linear(32 * 64 * 8, 128),
        nn.ReLU(),
        nn.Linear(128, n_classes),
    )


def predict_symbols(model, features: np.ndarray) -> list[str]:
    import torch

    model.eval()
    out: list[str] = []
    with torch.no_grad():
        for start in range(0, len(features), 128):
            logits = model(torch.as_tensor(features[start : start + 128]))
            for index in logits.argmax(dim=-1).tolist():
                if index == N_INDEX:
                    out.append("N")
                else:
                    root, quality = divmod(index, len(SIMPLIFIED_QUALITIES))
                    out.append(CANONICAL_ROOTS[root] + SIMPLIFIED_QUALITIES[quality])
    return out
