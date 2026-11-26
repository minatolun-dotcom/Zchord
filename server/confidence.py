"""Honest, bounded match strength derived from decoder frame margins.

A match strength is a normalized comparison score in ``[0, 1]``: how strongly
the observed chroma matched the chosen chord. It is **not** a calibrated
probability, a percentage, or a claim about the music's intent. The UI must
label it "match strength" until it has been empirically calibrated against
human annotations.
"""

from __future__ import annotations

import math

from server.decoder import FrameLabel
from server.schemas import ChordSegment

# A segment with no frames offers no evidence. Report the neutral floor rather
# than inventing a score; callers must not read it as "certainly no chord".
_NO_EVIDENCE_STRENGTH = 0.0


def _bounded(value: float) -> float:
    """Clamp one frame margin to the unit interval without fabricating data."""
    number = float(value)
    if math.isnan(number):
        return _NO_EVIDENCE_STRENGTH
    return min(1.0, max(0.0, number))


def match_strength(labels: list[FrameLabel], segments: list[ChordSegment]) -> list[float]:
    """Return each segment's mean frame margin, clamped to ``[0, 1]``.

    Frames whose time falls in ``[segment.start, segment.end)`` belong to that
    segment. Values are margins, never probabilities or percentages.
    """
    ordered = sorted(labels, key=lambda label: label.time)
    strengths: list[float] = []
    for segment in segments:
        values = [
            _bounded(label.confidence)
            for label in ordered
            if segment.start <= label.time < segment.end
        ]
        strengths.append(
            sum(values) / len(values) if values else _NO_EVIDENCE_STRENGTH
        )
    return strengths
