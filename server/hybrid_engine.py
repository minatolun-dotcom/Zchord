"""Hybrid engine: BTC chord identities placed on NNLS-v2 boundaries.

The v2 decoder finds chord changes reliably but invents false transitions;
BTC names chords reliably but misses some boundaries.  This engine takes the
time grid from v2 and the labels from BTC, then removes short, weakly held
labels.  Both underlying engines stay opt-in and their raw results are never
mutated.
"""

from __future__ import annotations

from pathlib import Path

from server import engine as engine_module
from server.benchmark_v2 import NNLSV2Engine
from server.btc_engine import BTCEngine
from server.schemas import AnalysisResult, ChordSegment


def _label_for_span(
    btc_segments: list[ChordSegment], start: float, end: float
) -> tuple[str, float]:
    """Return the BTC label with the longest overlap and its mean confidence."""
    label = "N"
    best_overlap = 0.0
    weighted = 0.0
    total = 0.0
    for segment in btc_segments:
        overlap = min(end, segment.end) - max(start, segment.start)
        if overlap <= 0:
            continue
        if overlap > best_overlap:
            best_overlap, label = overlap, segment.chord
        weighted += segment.confidence * overlap
        total += overlap
    confidence = min(1.0, max(0.0, weighted / total)) if total else 0.0
    return label, confidence


def _merge_short_runs(
    spans: list[dict], min_run_s: float
) -> list[dict]:
    """Fold short runs into the longer/stronger neighbour (hysteresis)."""
    merged = [dict(span) for span in spans]
    while len(merged) > 1:
        index = next(
            (
                i
                for i, span in enumerate(merged)
                if span["end"] - span["start"] < min_run_s
            ),
            None,
        )
        if index is None:
            break
        if index == 0:
            neighbour = 1
        elif index == len(merged) - 1:
            neighbour = index - 1
        else:
            left, right = merged[index - 1], merged[index + 1]
            neighbour = (
                index - 1
                if (
                    left["end"] - left["start"],
                    left["confidence"],
                )
                >= (
                    right["end"] - right["start"],
                    right["confidence"],
                )
                else index + 1
            )
        removed = merged.pop(index)
        target = merged[neighbour if neighbour < index else neighbour - 1]
        target["start"] = min(target["start"], removed["start"])
        target["end"] = max(target["end"], removed["end"])
        merged.sort(key=lambda span: span["start"])
    return merged


def _collapse_equal_labels(spans: list[dict]) -> list[dict]:
    merged: list[dict] = []
    for span in spans:
        if (
            merged
            and merged[-1]["chord"] == span["chord"]
            and abs(merged[-1]["end"] - span["start"]) < 1e-9
        ):
            merged[-1]["end"] = span["end"]
        else:
            merged.append(dict(span))
    return merged


class HybridEngine:
    name = "hybrid"
    engine_version = "hybrid-1"

    def analyze(self, wav_path: Path) -> AnalysisResult:
        btc = BTCEngine().analyze(wav_path)
        v2 = NNLSV2Engine().analyze(wav_path)
        if not v2.segments or not btc.segments:
            return v2.model_copy(
                update={"engine": self.name, "engine_version": self.engine_version}
            )

        boundaries = sorted({segment.start for segment in v2.segments})
        end = max(segment.end for segment in v2.segments)
        spans: list[dict] = []
        for start, stop in zip(boundaries, boundaries[1:] + [end]):
            if stop <= start:
                continue
            label, confidence = _label_for_span(btc.segments, start, stop)
            spans.append(
                {"start": start, "end": stop, "chord": label, "confidence": confidence}
            )

        beat = 60.0 / v2.bpm if v2.bpm and v2.bpm > 0 else 0.5
        spans = _collapse_equal_labels(
            _merge_short_runs(spans, max(0.25, 0.75 * beat))
        )
        segments = [
            ChordSegment(
                start=span["start"],
                end=span["end"],
                chord=span["chord"],
                confidence=float(span["confidence"]),
            )
            for span in spans
        ]
        strengths = [
            _label_for_span(btc.segments, segment.start, segment.end)[1]
            for segment in segments
        ]
        return AnalysisResult(
            segments=segments,
            instrument=engine_module.INSTRUMENT,
            model=engine_module.MODEL,
            bpm=v2.bpm,
            engine=self.name,
            engine_version=self.engine_version,
            key=v2.key,
            key_regions=v2.key_regions,
            match_strength=strengths,
            meter=v2.meter,
        )
